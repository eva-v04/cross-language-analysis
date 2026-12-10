# Building Cross-Language JavaScript Call Graphs

A web-based static analysis platform for constructing cross-language (polyglot) call graphs for npm packages with native C/C++ addons (N-API / Node-API). It integrates **Gasket** (native bridge extraction), **Ghidra** (binary decompilation & native call graph generation), and **Jelly** (JavaScript static call graph analysis) into a unified **Django** web interface.

---

## Requirements

Before setting up the project, ensure the following are installed on your system (Linux / WSL2 recommended):

* **Python 3.12+** (with `venv` and `pip`)
* **Node.js (v18+) & npm**
* **Java (JDK 17 or 21)** (required by Ghidra)
* **Docker** (running daemon with permissions for the current user, required for Gasket)

---

## Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/eva-v04/cross-language-analysis.git
```

```bash
cd cross-language-analysis
```

### 2. Set up the Python Virtual Enviroment
Create and activate the virtual environment inside the `web/` directory (expected by the analysis scripts), then install all dependencies including the local `ghidra-callgraph` package:

```bash
python3 -m venv web/djangoenv
source web/djangoenv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Install Ghidra 11.2.1
The native call graph generator requires `Ghidra 11.2.1` (Ghidra 12+ is not supported due to Jython removal).

1. Download ghidra_11.2.1_PUBLIC from the official Ghidra releases page.
2. Extract it directly into the root directory of the repository so that the path is:
`cross-language-analysis/ghidra_11.2.1_PUBLIC/`

### 4. Set Up Jelly & Gasket 
Install the Node.js dependencies for Jelly and pull the Gasket Docker image:
```bash
#jelly
cd jelly
npm install
npm run build
cd ..

#gasket
docker pull grgalex/gasket:0.1.0
```
### 5. Ensure Script Execution Permissions
Make sure all shell scripts are executable:
```bash 
chmod +x ghidra-callgraph/ghidra.sh
chmod +x web/analyze_gasket.sh web/analyze_jelly.sh web/analyze_cross.sh
```

### 6. Initialize the Django Database
```bash
cd web
python manage.py migrate
```


## Running the Application
1. Activate the virtual environment (if not already active):
```bash
source web/djangoenv/bin/activate
```
2. Start the Django server:
```bash
cd web
python manage.py runserver
```
3. Open your browser at `http://127.0.0.1:8000/`

## Project Structure
```text
cross-language-analysis/
├── ghidra-callgraph/       # Python wrapper & shell script for Ghidra native call graph extraction
├── ghidra_11.2.1_PUBLIC/   # Ghidra 11.2.1 installation (not tracked in Git)
├── jelly/                  # Modified Jelly static analyzer with cross-language bridge support
├── web/                    # Django web application & analysis orchestration scripts
│   ├── djangoenv/          # Python virtual environment (not tracked in Git)
│   ├── static/             # Frontend assets & generated analysis outputs
│   ├── webapp/             # Django views, models, and background tasks (tasks.py)
│   ├── analyze_cross.sh    # Orchestrates cross-language analysis with Jelly
│   ├── analyze_gasket.sh   # Runs Gasket via Docker to extract JS-to-C++ bridges
│   └── analyze_jelly.sh    # Runs standard JavaScript call graph analysis
├── requirements.txt        # Python dependencies (including editable ghidra-callgraph)
└── README.md
```