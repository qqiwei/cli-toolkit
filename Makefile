PYTHON ?= python3

.PHONY: test test-pomo test-mark test-highlight

test: test-pomo test-mark test-highlight

test-pomo:
	cd packages/pomo && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-mark:
	cd packages/mark && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-highlight:
	bash packages/highlight/tests/test_highlight.sh
