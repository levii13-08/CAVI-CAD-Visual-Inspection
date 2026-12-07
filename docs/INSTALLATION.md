# Installation and development

Use Python 3.10 or newer. Run all commands from the repository root.

```sh
git clone https://github.com/levii13-08/CAVI-CAD-Visual-Inspection.git
cd CAVI-CAD-Visual-Inspection
python -m venv .venv
```

Activate with `.venv\Scripts\Activate.ps1` on Windows PowerShell or
`source .venv/bin/activate` on Linux/macOS, then install:

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The application starts in upload mode when the local dataset is absent.
Upload a photograph, CAD render, stencil mask and JSON mapping. To use supplied
cases or dataset integration tests, obtain the original input files separately
and place them under `dataset/` using the paths in `config/cases/*.json`.
The original dataset, downloaded models, logs and generated reports are ignored
by Git. They are not distributed in this repository.

## Tests

```sh
python -m pip install -e '.[dashboard,test]'
python -m pytest tests/unit -q
```

The unit suite uses synthetic fixtures. Integration tests additionally require
the original dataset. DINOv2 tests require the optional registration dependency
and downloaded model cache:

```sh
python -m pip install -e '.[dashboard,test,registration]'
python -m cavi.features --download --root .
python -m pytest -q
```

See [test results](TEST_RESULTS.md) for existing evaluation details.

## Repository contents

- `src/cavi/`: complete inspection engine and command line interface.
- `app.py`: Streamlit application using the shared engine.
- `config/`: case manifests and inspection configuration.
- `pyproject.toml`: package metadata and dependency version ranges.
- `requirements.txt`: installation entry point for the application.
- `tests/`: unit and integration tests.
- `docs/`: installation, implementation history and evaluation documentation.

Run `python -m cavi --help` for CLI commands. Set up local inputs before running
`python -m cavi inspect --root .`; reports are written under `outputs/`.
