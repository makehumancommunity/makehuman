#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""A guided entry point to MakeHuman's existing modeling workflows."""

import gui
import gui3d
import mh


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
            'This build does not include an AI generation service. Prompts or '
            'photos cannot automatically create geometry, clothes, or animation. '
            'Use the image-reference tools to line up a picture in the viewport; '
            'the projection tool can project a reference onto the skin texture. '
            'Modeling and asset changes remain editable in MakeHuman.'))
        message.setWordWrap(True)

        tips = info.addWidget(gui.TextView(
            'Tip: load a front or side image in Background, align it with the '
            'model, then open Projection to project the visible reference onto '
            'the skin texture.'))
        tips.setWordWrap(True)


def load(app):
    category = app.getCategory('Modelling')
    taskview = DesignStudioTaskView(category)
    taskview.sortOrder = 0
    category.addTask(taskview)


def unload(app):
    pass
