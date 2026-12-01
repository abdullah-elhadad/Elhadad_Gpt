from pathlib import Path
from typing import List, Tuple
from dotenv import load_dotenv
import os
import certifi

from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from pypdf import PdfReader
import docx2txt
import pandas as pd

load_dotenv()

os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()

Path("uploads").mkdir(exist_ok=True)
Path("chroma_db").mkdir(exist_ok=True)

embeddings = GoogleGenerativeAIEmbeddings(model="gemini-embedding-001")

vectorstore = Chroma(
    collection_name="agentic_chatbot_docs",
    embedding_function=embeddings,
    persist_directory="chroma_db"
)



def _load_pages(file_path: str) -> List[Tuple[str, int | None]]:
    """Return text units with an optional 1-based PDF page number."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        reader = PdfReader(file_path)
        return [(page.extract_text() or "", index)
                for index, page in enumerate(reader.pages, start=1)]

    if suffix == ".docx":
        return [(docx2txt.process(file_path), None)]

    if suffix in [".txt", ".md", ".py", ".csv"]:
        return [(path.read_text(encoding="utf-8", errors="ignore"), None)]

    if suffix in [".xlsx", ".xls"]:
        workbook = pd.ExcelFile(file_path)
        units = []
        for sheet in workbook.sheet_names:
            frame = pd.read_excel(file_path, sheet_name=sheet)
            units.append((f"Sheet: {sheet}\n" + frame.to_csv(index=False), None))
        return units

    raise ValueError("Unsupported file type. Upload PDF, DOCX, TXT, MD, PY, CSV, XLSX, or XLS.")


def read_file_text(file_path: str) -> str:
    return "\n\n".join(text for text, _ in _load_pages(file_path))


def add_document_to_rag(file_path: str, thread_id: str):
    pages = _load_pages(file_path)
    if not any(text.strip() for text, _ in pages):
        raise ValueError("No text could be extracted from this file.")

    splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=150)
    docs: List[Document] = []

    for page_text, page_number in pages:
        if not page_text.strip():
            continue
        for chunk in splitter.split_text(page_text):
            metadata = {
                "thread_id": thread_id,
                "source": Path(file_path).name,
            }
            if page_number is not None:
                metadata["page"] = page_number
            docs.append(Document(page_content=chunk, metadata=metadata))

    if not docs:
        raise ValueError("No text chunks could be created from this file.")

    vectorstore.add_documents(docs)
    return {"filename": Path(file_path).name, "chunks": len(docs)}


def retrieve_from_rag(query: str, thread_id: str, k: int = 4) -> str:
    docs = vectorstore.similarity_search(
        query,
        k=k,
        filter={"thread_id": thread_id}
    )

    if not docs:
        return "No relevant uploaded document content found."

    results = []

    for i, doc in enumerate(docs, start=1):
        source = doc.metadata.get("source", "uploaded document")
        page = doc.metadata.get("page")
        location = f", page {page}" if page is not None else ""
        results.append(
            f"[Source {i}: {source}{location}]\n{doc.page_content}"
        )

    return "\n\n".join(results)