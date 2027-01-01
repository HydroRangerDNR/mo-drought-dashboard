"""The c814t chart's own checks: those of all four outlooks, in c610p.py."""
from dock_checks.c610p import check_outlook


def check(c, lab, base):
    check_outlook(c, lab, base, 'c814t')
