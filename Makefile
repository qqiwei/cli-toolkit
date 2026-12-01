PYTHON ?= python3

.PHONY: test test-pomo test-mark test-clipboard test-highlight test-drop test-filepath test-letter test-caff sync-picker check-picker

test: check-picker test-pomo test-mark test-clipboard test-highlight test-drop test-filepath test-letter test-caff

test-pomo:
	cd packages/pomo && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-mark:
	cd packages/mark && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-clipboard:
	cd packages/clipboard && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-highlight:
	bash packages/highlight/tests/test_highlight.sh

test-drop:
	bash packages/drop/tests/test_drop.sh

test-filepath:
	bash packages/filepath/tests/test_filepath.sh

test-letter:
	bash packages/letter/tests/test_letter_cases.sh

test-caff:
	bash packages/caff/tests/test_caff.sh

sync-picker:
	cp packages/common/picker.py packages/mark/mark_cli/picker.py
	cp packages/common/picker.py packages/clipboard/clipboard_cli/picker.py

check-picker:
	cmp -s packages/common/picker.py packages/mark/mark_cli/picker.py
	cmp -s packages/common/picker.py packages/clipboard/clipboard_cli/picker.py
