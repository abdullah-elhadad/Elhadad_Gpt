import math
import ast
import operator
from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_tavily import TavilySearch
from database import save_memory, search_memory
from rag import retrieve_from_rag
from data_analysis import analyze_uploaded_data
import re
from langchain_core.runnables import RunnableConfig

load_dotenv()




web_search = TavilySearch(
    max_results=5,
    topic="general",
    search_depth="advanced"
)


@tool
def calculator(expression: str) -> str:
    """
    Useful for simple math calculations.
    Supports numbers and + - * / % ( ) only.
    Example: 2 + 2, (10 + 5) * 3 / 2
    """

    if len(expression) > 100:
        return "Calculation error: expression is too long."

    if not re.fullmatch(r"[0-9+\-*/%(). ]+", expression) or "**" in expression:
        return "Calculation error: only numbers and + - * / % ( ) are allowed."

    operators = {
        ast.Add: operator.add, ast.Sub: operator.sub,
        ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    def calculate(node):
        if isinstance(node, ast.Expression):
            return calculate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in operators:
            return operators[type(node.op)](calculate(node.left), calculate(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in operators:
            return operators[type(node.op)](calculate(node.operand))
        raise ValueError("Unsupported expression.")

    try:
        tree = ast.parse(expression, mode="eval")
        return str(calculate(tree))
    except Exception as e:
        return f"Calculation error: {e}"
    

@tool
def search_uploaded_documents(query: str, config: RunnableConfig) -> str:
    """
    Search uploaded documents for relevant information.
    Use this when the user asks about uploaded PDFs, DOCX, TXT, notes, files, or documents.
    """
    thread_id = config["configurable"]["thread_id"]
    return retrieve_from_rag(query=query, thread_id=thread_id)


@tool
def remember_this(memory: str, config: RunnableConfig) -> str:
    """
    Save an important user preference or fact into long-term memory.
    Use this when the user asks you to remember something.
    """
    thread_id = config["configurable"]["thread_id"]
    return save_memory(thread_id=thread_id, memory=memory)


@tool
def recall_memory(query: str, config: RunnableConfig) -> str:
    """
    Recall saved long-term memories about the user or this conversation.
    """
    thread_id = config["configurable"]["thread_id"]
    return search_memory(thread_id=thread_id, query=query)




tools = [
    calculator,
    search_uploaded_documents,
    remember_this,
    recall_memory,
    analyze_uploaded_data,
    web_search
]