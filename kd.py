#!/usr/bin/env python3
"""Run K$:  python kd.py            (terminal)
           python kd.py file.kd    (run a program)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kdollar.__main__ import main

sys.exit(main())
