#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""A guided entry point to MakeHuman's existing modeling workflows."""

import json
import math
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit

import gui
import gui3d
import mh
from PyQt5 import QtCore


class AIRequestWorker(QtCore.QThread):
    completed = QtCore.pyqtSignal(object, str)

    def __init__(self, base_url, api_key, model, prompt, modifiers):
        super(AIRequestWorker, self).__init__()
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.prompt = prompt
        self.modifiers = modifiers

    def run(self):
        try:
            endpoint = self._endpoint(self.base_url)
            messages = [
                {
                    'role': 'system',
                    'content': (
                        'Suggest body-shape changes using only the supplied MakeHuman '
                        'modifier names. Return JSON only in this exact form: '
                        '{"modifiers":[{"name":"exact modifier name","value":0.5}]}. '
                        'Each value must be a number from 0 to 1. Return at most 12 '
                        'modifiers and do not include code or other keys.'
                    )
                },
                {
                    'role': 'user',
                    'content': 'Current modifiers and values: %s\n\nRequest: %s' % (
                        json.dumps(self.modifiers, ensure_ascii=True),
                        self.prompt
                    )
                }
            ]
            body = json.dumps({
                'model': self.model,
                'temperature': 0.2,
                'messages': messages
            }).encode('utf-8')
            request = urllib.request.Request(
                endpoint,
                data=body,
                headers={
                    'Authorization': 'Bearer ' + self.api_key,
                    'Content-Type': 'application/json'
                },
                method='POST'
            )
            with urllib.request.urlopen(request, timeout=45) as response:
                response_body = response.read(1024 * 1024 + 1)
            if len(response_body) > 1024 * 1024:
                raise ValueError('AI response exceeded the 1 MiB limit.')

            response_data = json.loads(response_body.decode('utf-8'))
            content = response_data['choices'][0]['message']['content']
            if isinstance(content, list):
                content = ''.join(
                    part.get('text', '') for part in content
                    if isinstance(part, dict)
                )
            if not isinstance(content, str):
                raise ValueError('AI response content was not text.')
            content = content.strip()
            if content.startswith('```') and content.endswith('```'):
                content = content[3:-3].strip()
                if content.startswith('json'):
                    content = content[4:].strip()

            self.completed.emit(json.loads(content), '')
        except urllib.error.HTTPError as error:
            self.completed.emit(
                None, 'AI service returned HTTP %s: %s' % (error.code, error.reason)
            )
        except (urllib.error.URLError, OSError) as error:
            self.completed.emit(None, 'Could not reach the AI service: %s' % error)
        except (ValueError, KeyError, TypeError, IndexError) as error:
            self.completed.emit(None, 'Invalid AI response: %s' % error)

    @staticmethod
    def _endpoint(base_url):
        parsed = urlsplit(base_url.strip())
        if parsed.scheme not in ('https', 'http') or not parsed.hostname:
            raise ValueError('Enter an http(s) API base URL.')
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('The API URL must not contain credentials or query parameters.')
        if parsed.scheme == 'http' and parsed.hostname not in (
                'localhost', '127.0.0.1', '::1'):
            raise ValueError('Use HTTPS for non-local AI services.')

        path = parsed.path.rstrip('/')
        if not path.endswith('/chat/completions'):
            if not path.endswith('/v1'):
                path += '/v1'
            path += '/chat/completions'
        return urlunsplit((parsed.scheme, parsed.netloc, path, '', ''))


class ModifierSuggestionsAction(gui3d.Action):
    def __init__(self, human, before, after):
        super(ModifierSuggestionsAction, self).__init__(
            'Apply AI body-shape suggestions'
        )
        self.human = human
        self.before = before
        self.after = after

    def do(self):
        self._assign(self.after)
        return True

    def undo(self):
        self._assign(self.before)
        return True

    def _assign(self, values):
        symmetry_enabled = self.human.symmetryModeEnabled
        self.human.symmetryModeEnabled = False
        try:
            for name, value in values.items():
                self.human.getModifier(name).setValue(value)
        finally:
            self.human.symmetryModeEnabled = symmetry_enabled
        self.human.applyAllTargets()
        mh.redraw()


class WorkflowButton(gui.Button):
    def __init__(self, label, category, task):
        super(WorkflowButton, self).__init__(label)
        self.category = category
        self.task = task

    def onClicked(self, event):
        mh.changeTask(self.category, self.task)


class DesignStudioTaskView(gui3d.TaskView):
    def __init__(self, category):
        gui3d.TaskView.__init__(self, category, 'Design Studio')

        intro = self.addLeftWidget(gui.GroupBox('Create a character'))
        note = intro.addWidget(gui.TextView(
            'Build and refine a character with MakeHuman’s local modeling, '
            'asset, material, animation, and export tools.'))
        note.setWordWrap(True)

        workflows = [
            ('Adjust body shape', 'Modelling', 'Custom'),
            ('Choose clothes', 'Geometries', 'Clothes'),
            ('Set skin and materials', 'Materials', 'Material'),
            ('Pose or animate', 'Pose/Animate', 'Animations'),
            ('Load an image reference', 'Settings', 'Background'),
            ('Project reference onto skin texture', 'Utilities', 'Projection'),
            ('Export the model', 'Files', 'Export'),
        ]
        for label, destination, task in workflows:
            intro.addWidget(WorkflowButton(label, destination, task))

        info = self.addRightWidget(gui.GroupBox('AI and image workflow'))
        message = info.addWidget(gui.TextView(
            'Connect an OpenAI-compatible service to suggest values for existing '
            'body-shape controls. Suggestions are previewed before applying and '
            'can be undone. This does not generate geometry, clothes, or animation.'))
        message.setWordWrap(True)

        self.baseUrl = info.addWidget(gui.TextEdit(
            os.environ.get('MAKEHUMAN_AI_BASE_URL', '')
        ))
        self.baseUrl.setPlaceholderText('OpenAI-compatible API base URL')
        self.model = info.addWidget(gui.TextEdit(
            os.environ.get('MAKEHUMAN_AI_MODEL', '')
        ))
        self.model.setPlaceholderText('Model name')
        self.prompt = info.addWidget(gui.DocumentEdit())
        self.prompt.setPlaceholderText(
            'Describe the body-shape changes you want to explore'
        )
        self.result = info.addWidget(gui.DocumentEdit())
        self.result.setReadOnly(True)
        self.status = info.addWidget(gui.TextView(
            'API key is read from MAKEHUMAN_AI_API_KEY and is never saved by this app. '
            'Your prompt and current modifier names/values are sent to the configured '
            'service.'
        ))
        self.status.setWordWrap(True)
        self.generateButton = info.addWidget(gui.Button('Suggest body shape'))
        self.applyButton = info.addWidget(gui.Button('Apply suggestions'))
        self.applyButton.setEnabled(False)

        @self.generateButton.mhEvent
        def onGenerate(event):
            self._requestSuggestions()

        @self.applyButton.mhEvent
        def onApply(event):
            self._applySuggestions()

        tips = info.addWidget(gui.TextView(
            'For image references, load a front or side image in Settings > Background, '
            'align it in the viewport, then use Utilities > Projection to project it '
            'onto the skin texture.'
        ))
        tips.setWordWrap(True)

        self._worker = None
        self._requestHuman = None
        self._requestValues = {}
        self._pendingSuggestions = {}

    def _requestSuggestions(self):
        if self._worker is not None and self._worker.isRunning():
            return

        base_url = self.baseUrl.getText().strip()
        model = self.model.getText().strip()
        api_key = os.environ.get('MAKEHUMAN_AI_API_KEY', '').strip()
        prompt = self.prompt.getText().strip()
        if not base_url or not model or not api_key or not prompt:
            self.status.setText(
                'Enter an API base URL, model, and prompt, and set '
                'MAKEHUMAN_AI_API_KEY before starting.'
            )
            return

        self._requestHuman = gui3d.app.selectedHuman
        self._requestValues = {
            modifier.fullName: float(modifier.getValue())
            for modifier in self._requestHuman.modifiers
        }
        self._pendingSuggestions = {}
        self.applyButton.setEnabled(False)
        self.result.setText('')
        self.status.setText('Requesting suggestions...')
        self.generateButton.setEnabled(False)

        self._worker = AIRequestWorker(
            base_url, api_key, model, prompt,
            [
                {'name': name, 'value': value}
                for name, value in self._requestValues.items()
            ]
        )
        self._worker.completed.connect(self._onSuggestionsReceived)
        self._worker.finished.connect(self._onRequestFinished)
        self._worker.start()

    def _onSuggestionsReceived(self, response, error):
        if error:
            self.status.setText(error)
            return
        if not isinstance(response, dict) or not isinstance(
                response.get('modifiers'), list):
            self.status.setText(
                'The AI response must be JSON with a "modifiers" list.'
            )
            return
        if len(response['modifiers']) > 12:
            self.status.setText('The AI returned more than 12 suggestions; none were applied.')
            return

        suggestions = {}
        for item in response['modifiers']:
            if not isinstance(item, dict):
                self.status.setText('The AI returned a malformed modifier entry.')
                return
            name = item.get('name')
            value = item.get('value')
            if not isinstance(name, str) or name not in self._requestValues:
                self.status.setText(
                    'The AI suggested an unknown modifier; nothing was applied.'
                )
                return
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                self.status.setText(
                    'Modifier values must be finite numbers from 0 to 1.'
                )
                return
            try:
                value = float(value)
            except OverflowError:
                self.status.setText(
                    'Modifier values must be finite numbers from 0 to 1.'
                )
                return
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                self.status.setText(
                    'Modifier values must be finite numbers from 0 to 1.'
                )
                return
            if name in suggestions:
                self.status.setText('The AI returned a duplicate modifier.')
                return
            suggestions[name] = value

        if not suggestions:
            self.status.setText('The AI did not suggest any modifier changes.')
            return

        self._pendingSuggestions = suggestions
        self.result.setText('\n'.join(
            '%s: %.3f -> %.3f' % (
                name, self._requestValues[name], value
            )
            for name, value in suggestions.items()
        ))
        self.status.setText(
            'Review the suggestions, then choose Apply suggestions. '
            'You can undo the change with MakeHuman Undo.'
        )
        self.applyButton.setEnabled(True)

    def _onRequestFinished(self):
        self.generateButton.setEnabled(True)
        self._worker = None

    def _applySuggestions(self):
        human = self._requestHuman
        if human is None or human is not gui3d.app.selectedHuman:
            self.status.setText(
                'The active character changed. Request new suggestions before applying.'
            )
            self.applyButton.setEnabled(False)
            return
        if not self._pendingSuggestions:
            return

        before = {
            name: float(human.getModifier(name).getValue())
            for name in self._pendingSuggestions
        }
        gui3d.app.do(ModifierSuggestionsAction(
            human, before, dict(self._pendingSuggestions)
        ))
        self._pendingSuggestions = {}
        self.applyButton.setEnabled(False)
        self.status.setText('Suggestions applied. Use MakeHuman Undo to revert.')


def load(app):
    category = app.getCategory('Modelling')
    taskview = DesignStudioTaskView(category)
    taskview.sortOrder = 0
    category.addTask(taskview)


def unload(app):
    pass
