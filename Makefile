.RECIPEPREFIX := >
<<<<<<< HEAD
.PHONY: setup lint test viz-gif evals

setup:
>pip install gym numpy pillow imageio openai anthropic google-generativeai python-dotenv pyyaml requests
=======
.PHONY: setup lint test viz-gif evals

setup:
>pip install gym numpy pillow imageio openai anthropic google-generativeai python-dotenv pyyaml requests
>>>>>>> c353b57 (feat: add multi-provider eval harness)

lint:
>python -m py_compile $$(find src -name "*.py")

test:
>pytest -q

viz-gif:
>python scripts/generate_virtual_office_gif.py --out assets/virtual-office.gif --width 1280 --height 820 --fps 15 --seconds 6 --content-offset-y 70

evals:
>python scripts/run_model_eval.py --suite-file docs/eval-suites/galaxy-large.yaml --suite galaxy-large || true; \
  python scripts/summarize_evals.py --suite galaxy-large
<<<<<<< HEAD
=======

evals:
>python scripts/run_model_eval.py --suite-file docs/eval-suites/galaxy-large.yaml --suite galaxy-large || true; \
  python scripts/summarize_evals.py --suite galaxy-large
>>>>>>> c353b57 (feat: add multi-provider eval harness)
