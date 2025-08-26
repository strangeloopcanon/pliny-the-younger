.RECIPEPREFIX := >
.PHONY: setup lint test

setup:
>pip install gym numpy

lint:
>python -m py_compile $$(find src -name "*.py")

test:
>pytest -q
