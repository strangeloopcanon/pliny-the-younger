.RECIPEPREFIX := >
.PHONY: setup lint test viz-gif

setup:
>pip install gym numpy pillow imageio

lint:
>python -m py_compile $$(find src -name "*.py")

test:
>pytest -q

viz-gif:
>python scripts/generate_virtual_office_gif.py --out assets/virtual-office.gif --width 1280 --height 820 --fps 15 --seconds 6 --content-offset-y 70
