# Elhadad_Gpt


## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/abdullah-elhadad/Elhadad_Gpt.git
```

### 2. Navigate to the project directory

```bash
cd BappyGPT
```

### 3. Create a virtual environment

Using conda:

```bash
conda create -n elhadadpt python=3.11 -y
```
### 4. Activate the virtual environment

```bash
conda activate elhadadgpt 

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

---

## Environment Variables

Create a `.env` file in the project root directory.

```env
GOOGLE_API_KEY=your_google_api_key
GOOGLE_MODEL=gemini-2.5-flash

TAVILY_API_KEY=your_tavily_api_key

LANGSMITH_TRACING=false
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_PROJECT=bappygpt
```

If you do not want to use LangSmith tracing, keep:

```env
LANGSMITH_TRACING=false
```

---
