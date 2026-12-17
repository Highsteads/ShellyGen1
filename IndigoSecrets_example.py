#! /usr/bin/env python
# -*- coding: utf-8 -*-
# Filename:    IndigoSecrets_example.py
# Description: The Shelly Gen 1 plugin's keys for IndigoSecrets.py. Copy the lines
#              you need into IndigoSecrets.py and fill them in. That file lives at
#                  /Library/Application Support/Perceptive Automation/IndigoSecrets.py
#              and is never committed to git. Every key here is optional: the
#              plugin's Configure dialog holds the same settings, and is used
#              when the file or a key is missing.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     2.0

# The login of your Gen 1 Shellys, only if you have set one on them. One login is
# used for every Gen 1 Shelly that asks for one, and it is sent only to a Shelly
# that says it has a login. These are separate from the Shelly Direct plugin's
# SHELLY_USERNAME and SHELLY_PASSWORD, so a Gen 2 login is never sent to a Gen 1
# Shelly. A blank user name means "admin", the Shelly's own default.
SHELLY_GEN1_USERNAME = ""
SHELLY_GEN1_PASSWORD = ""

# The address your Shellys use to reach this Mac, for instant updates (the
# fallback is the IP address in Plugins -> Shelly Gen 1 -> Configure).
INDIGO_SERVER_IP = ""

# Extra subnets for Discover to search, as whole private /24 subnets separated by
# commas, for example "192.168.1.0/24, 192.168.2.0/24". Discover also searches
# this Mac's subnet and those of the Shellys you already have.
SHELLY_DISCOVERY_SUBNETS = ""
