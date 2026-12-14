#!/bin/bash

#/*
# * This file is part of TangoMan package.
# *
# * Copyright (c) 2026 "Matthias Morin" <mat@tangoman.io>
# *
# * This source file is subject to the MIT license that is bundled
# * with this source code in the file LICENSE.
# */

./installer.py uninstall -vvv backlog.py bookmarks.py conv-*.py g*.py history-*.py jira-rest.py md-*.py models.py moments.py optimize-svg.py ovhcloud.py
./installer.py install -vvv backlog.py bookmarks.py conv-*.py g*.py history-*.py jira-rest.py md-*.py models.py moments.py optimize-svg.py ovhcloud.py
