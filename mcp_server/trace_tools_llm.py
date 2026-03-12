"""
LLM-Enhanced Traceability Tools with Deterministic Verification

This module provides Model Context Protocol (MCP) tools for building traceability
matrices using hybrid LLM semantic analysis + deterministic verification.

Features:
- LLM-based semantic traceability link generation
- Deterministic evidence-based verification (5 checks)
- Automatic hallucination detection and rejection
- Confidence scoring and rectification
- Comparison HTML reports (LLM vs Deterministic)
- Bidirectional completeness and coverage completeness reporting

Author: UC3 Engineering Agent System
"""

import os
import sys
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET
import ast
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from fastmcp import FastMCP
from openai import OpenAI

# Initialize MCP server
mcp = FastMCP("LLM-Enhanced Traceability Tools")

# ============================================================================
# Database Schema
# ============================================================================

class TraceabilityDatabaseLLM:
    """SQLite database for LLM-verified traceability with verification metadata."""
    
    def __init__(self, db_path: str = "traceability_llm.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self._initialize_schema()
    
    def _initialize_schema(self):
        """Create database schema with LLM verification fields."""
        
        # Requirements table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS requirements (
                id TEXT PRIMARY KEY,
                name TEXT,
                text TEXT,
                type TEXT,
                source TEXT
            )
        """)
        
        # Design elements table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS design_elements (
                id TEXT PRIMARY KEY,
                name TEXT,
                type TEXT,
                description TEXT,
                requirements TEXT
            )
        """)
        
        # Code elements table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS code_elements (
                id TEXT PRIMARY KEY,
                name TEXT,
                type TEXT,
                file TEXT,
                line_number INTEGER,
                docstring TEXT,
                excluded INTEGER DEFAULT 0,
                excluded_reason TEXT
            )
        """)
        
        # LLM-verified traceability links
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS traceability_links_llm (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT,
                source_id TEXT,
                source_name TEXT,
                target_type TEXT,
                target_id TEXT,
                target_name TEXT,
                link_type TEXT,
                llm_confidence REAL,
                llm_reasoning TEXT,
                verification_status TEXT,
                verification_score INTEGER,
                final_confidence REAL,
                deterministic_evidence TEXT,
                llm_missed BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Analysis sessions
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS analysis_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                total_llm_suggestions INTEGER,
                confirmed_count INTEGER,
                uncertain_count INTEGER,
                rejected_count INTEGER,
                deterministic_only_count INTEGER,
                hallucination_rate REAL,
                precision_score REAL,
                recall_score REAL,
                f1_score REAL
            )
        """)
        
        # Unit test results table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS test_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requirement_id TEXT,
                test_name TEXT,
                status TEXT,
                notes TEXT,
                run_session TEXT,
                run_timestamp TEXT
            )
        """)

        # LLM-generated code element ↔ unit test links
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS code_test_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code_element_name TEXT,
                test_name TEXT,
                llm_reasoning TEXT
            )
        """)

        self.conn.commit()

    def store_test_results(self, results: List[Dict[str, Any]], run_session: str = "", run_timestamp: str = ""):
        """Store unit test results parsed from results.md."""
        self.cursor.execute("DELETE FROM test_results")
        for r in results:
            self.cursor.execute("""
                INSERT INTO test_results (requirement_id, test_name, status, notes, run_session, run_timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                r.get("requirement_id", ""),
                r.get("test_name", ""),
                r.get("status", ""),
                r.get("notes", ""),
                run_session,
                run_timestamp,
            ))
        self.conn.commit()

    def get_test_results(self) -> List[Dict[str, Any]]:
        """Retrieve all test results from database."""
        try:
            self.cursor.execute(
                "SELECT requirement_id, test_name, status, notes, run_session, run_timestamp FROM test_results"
            )
            return [
                {"requirement_id": r[0], "test_name": r[1], "status": r[2],
                 "notes": r[3], "run_session": r[4], "run_timestamp": r[5]}
                for r in self.cursor.fetchall()
            ]
        except Exception:
            return []

    def store_code_test_links(self, links: List[Dict[str, Any]]):
        """Store LLM-generated code element ↔ unit test links."""
        self.cursor.execute("DELETE FROM code_test_links")
        for lnk in links:
            self.cursor.execute(
                "INSERT INTO code_test_links (code_element_name, test_name, llm_reasoning) VALUES (?, ?, ?)",
                (lnk.get("code_element_name", ""), lnk.get("test_name", ""), lnk.get("llm_reasoning", ""))
            )
        self.conn.commit()

    def get_code_test_links(self) -> List[Dict[str, Any]]:
        """Retrieve all LLM code↔test links."""
        try:
            self.cursor.execute("SELECT code_element_name, test_name, llm_reasoning FROM code_test_links")
            return [{"code_element_name": r[0], "test_name": r[1], "llm_reasoning": r[2]} for r in self.cursor.fetchall()]
        except Exception:
            return []

    def store_traceability_link(self, link: Dict[str, Any]):
        """Store LLM-verified traceability link."""
        evidence_json = json.dumps(link.get("deterministic_evidence", []))
        
        self.cursor.execute("""
            INSERT INTO traceability_links_llm (
                source_type, source_id, source_name,
                target_type, target_id, target_name,
                link_type, llm_confidence, llm_reasoning,
                verification_status, verification_score, final_confidence,
                deterministic_evidence, llm_missed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            link.get("source_type", ""),
            link.get("source_id", ""),
            link.get("source_name", ""),
            link.get("target_type", ""),
            link.get("target_id", ""),
            link.get("target_name", ""),
            link.get("link_type", ""),
            link.get("llm_confidence", 0.0),
            link.get("llm_reasoning", ""),
            link.get("verification_status", ""),
            link.get("verification_score", 0),
            link.get("final_confidence", 0.0),
            evidence_json,
            link.get("llm_missed", False)
        ))
        self.conn.commit()
    
    def store_analysis_session(self, stats: Dict[str, Any]):
        """Store analysis session statistics."""
        self.cursor.execute("""
            INSERT INTO analysis_sessions (
                total_llm_suggestions, confirmed_count, uncertain_count,
                rejected_count, deterministic_only_count, hallucination_rate,
                precision_score, recall_score, f1_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            stats.get("total_llm_suggestions", 0),
            stats.get("confirmed_count", 0),
            stats.get("uncertain_count", 0),
            stats.get("rejected_count", 0),
            stats.get("deterministic_only_count", 0),
            stats.get("hallucination_rate", 0.0),
            stats.get("precision", 0.0),
            stats.get("recall", 0.0),
            stats.get("f1_score", 0.0)
        ))
        self.conn.commit()
        return self.cursor.lastrowid  # Return session ID

    def store_requirements(self, requirements: List[Dict[str, Any]]):
        """Store parsed requirements."""
        self.cursor.execute("DELETE FROM requirements")  # Clear existing
        for req in requirements:
            self.cursor.execute("""
                INSERT OR REPLACE INTO requirements (id, name, text, type, source)
                VALUES (?, ?, ?, ?, ?)
            """, (
                req.get("id", ""),
                req.get("name", ""),
                req.get("text", ""),
                req.get("type", ""),
                req.get("source", "xml")
            ))
        self.conn.commit()

    def store_design_elements(self, design_elements: List[Dict[str, Any]]):
        """Store parsed design elements."""
        self.cursor.execute("DELETE FROM design_elements")  # Clear existing
        for elem in design_elements:
            self.cursor.execute("""
                INSERT OR REPLACE INTO design_elements (id, name, type, description, requirements)
                VALUES (?, ?, ?, ?, ?)
            """, (
                elem.get("id", ""),
                elem.get("name", ""),
                elem.get("type", ""),
                elem.get("description", ""),
                json.dumps(elem.get("requirements", []))
            ))
        self.conn.commit()

    def store_code_elements(self, code_elements: List[Dict[str, Any]]):
        """Store parsed code elements."""
        self.cursor.execute("DELETE FROM code_elements")  # Clear existing
        for elem in code_elements:
            self.cursor.execute("""
                INSERT OR REPLACE INTO code_elements (id, name, type, file, line_number, docstring, excluded, excluded_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                elem.get("id", ""),
                elem.get("name", ""),
                elem.get("type", ""),
                elem.get("file", ""),
                elem.get("line_number", 0),
                elem.get("docstring", "")[:500],  # Truncate long docstrings
                1 if elem.get("excluded") else 0,
                elem.get("excluded_reason", "")
            ))
        self.conn.commit()

    def store_architecture_blocks(self, architecture_blocks: List[Dict[str, Any]]):
        """Store parsed architecture blocks."""
        # Create table if not exists
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS architecture_blocks (
                id TEXT PRIMARY KEY,
                name TEXT,
                type TEXT,
                allocated_requirements TEXT
            )
        """)
        self.cursor.execute("DELETE FROM architecture_blocks")  # Clear existing
        for block in architecture_blocks:
            self.cursor.execute("""
                INSERT OR REPLACE INTO architecture_blocks (id, name, type, allocated_requirements)
                VALUES (?, ?, ?, ?)
            """, (
                block.get("id", ""),
                block.get("name", ""),
                block.get("type", ""),
                json.dumps(block.get("allocated_requirements", []))
            ))
        self.conn.commit()

    def store_traceability_map(self, traceability_map: List[Dict[str, Any]]):
        """Store traceability map from XML."""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS traceability_map (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requirement_id TEXT,
                component TEXT
            )
        """)
        self.cursor.execute("DELETE FROM traceability_map")  # Clear existing
        for mapping in traceability_map:
            self.cursor.execute("""
                INSERT INTO traceability_map (requirement_id, component)
                VALUES (?, ?)
            """, (
                mapping.get("requirement_id", ""),
                mapping.get("component", "")
            ))
        self.conn.commit()

    def get_requirements(self) -> List[Dict[str, Any]]:
        """Retrieve all requirements from database."""
        self.cursor.execute("SELECT id, name, text, type, source FROM requirements")
        rows = self.cursor.fetchall()
        return [{"id": r[0], "name": r[1], "text": r[2], "type": r[3], "source": r[4]} for r in rows]

    def get_design_elements(self) -> List[Dict[str, Any]]:
        """Retrieve all design elements from database."""
        self.cursor.execute("SELECT id, name, type, description, requirements FROM design_elements")
        rows = self.cursor.fetchall()
        result = []
        for r in rows:
            elem = {"id": r[0], "name": r[1], "type": r[2], "description": r[3]}
            try:
                elem["requirements"] = json.loads(r[4]) if r[4] else []
            except:
                elem["requirements"] = []
            result.append(elem)
        return result

    def get_code_elements(self) -> List[Dict[str, Any]]:
        """Retrieve all code elements from database, including exclusion flags."""
        self.cursor.execute("SELECT id, name, type, file, line_number, docstring, excluded, excluded_reason FROM code_elements")
        rows = self.cursor.fetchall()
        result = []
        for r in rows:
            elem = {"id": r[0], "name": r[1], "type": r[2], "file": r[3], "line_number": r[4], "docstring": r[5]}
            if r[6]:  # excluded flag (stored as INTEGER 0/1)
                elem["excluded"] = True
                elem["excluded_reason"] = r[7] or ""
            result.append(elem)
        return result

    def get_architecture_blocks(self) -> List[Dict[str, Any]]:
        """Retrieve all architecture blocks from database."""
        try:
            self.cursor.execute("SELECT id, name, type, allocated_requirements FROM architecture_blocks")
            rows = self.cursor.fetchall()
            result = []
            for r in rows:
                block = {"id": r[0], "name": r[1], "type": r[2]}
                try:
                    block["allocated_requirements"] = json.loads(r[3]) if r[3] else []
                except:
                    block["allocated_requirements"] = []
                result.append(block)
            return result
        except sqlite3.OperationalError:
            return []  # Table doesn't exist yet

    def get_traceability_map(self) -> List[Dict[str, Any]]:
        """Retrieve traceability map from database."""
        try:
            self.cursor.execute("SELECT requirement_id, component FROM traceability_map")
            rows = self.cursor.fetchall()
            return [{"requirement_id": r[0], "component": r[1]} for r in rows]
        except sqlite3.OperationalError:
            return []  # Table doesn't exist yet

    def get_traceability_links(self) -> List[Dict[str, Any]]:
        """Retrieve all LLM-verified traceability links."""
        self.cursor.execute("""
            SELECT source_type, source_id, source_name, target_type, target_id, target_name,
                   link_type, llm_confidence, llm_reasoning, verification_status,
                   verification_score, final_confidence, deterministic_evidence, llm_missed
            FROM traceability_links_llm
            ORDER BY created_at DESC
        """)
        rows = self.cursor.fetchall()
        result = []
        for r in rows:
            link = {
                "source_type": r[0], "source_id": r[1], "source_name": r[2],
                "target_type": r[3], "target_id": r[4], "target_name": r[5],
                "link_type": r[6], "llm_confidence": r[7], "llm_reasoning": r[8],
                "verification_status": r[9], "verification_score": r[10],
                "final_confidence": r[11], "llm_missed": bool(r[13])
            }
            try:
                link["deterministic_evidence"] = json.loads(r[12]) if r[12] else []
            except:
                link["deterministic_evidence"] = []
            result.append(link)
        return result

    def get_latest_session(self) -> Dict[str, Any]:
        """Get the latest analysis session statistics."""
        self.cursor.execute("""
            SELECT id, timestamp, total_llm_suggestions, confirmed_count, uncertain_count,
                   rejected_count, deterministic_only_count, hallucination_rate,
                   precision_score, recall_score, f1_score
            FROM analysis_sessions
            ORDER BY id DESC LIMIT 1
        """)
        row = self.cursor.fetchone()
        if row:
            return {
                "session_id": row[0], "timestamp": row[1],
                "total_llm_suggestions": row[2], "confirmed_count": row[3],
                "uncertain_count": row[4], "rejected_count": row[5],
                "deterministic_only_count": row[6], "hallucination_rate": row[7],
                "precision": row[8], "recall": row[9], "f1_score": row[10]
            }
        return {}

    def clear_traceability_links(self):
        """Clear all traceability links (for new analysis)."""
        self.cursor.execute("DELETE FROM traceability_links_llm")
        self.conn.commit()

    def close(self):
        """Close database connection."""
        self.conn.close()


# ============================================================================
# Utility Functions
# ============================================================================

def _normalize_path(path: str) -> str:
    """Normalize file path."""
    return str(Path(path).resolve())


def _load_input_data(data: Any, data_type: str) -> Dict:
    """Load and validate input data (dict or JSON string)."""
    if isinstance(data, dict):
        return data
    elif isinstance(data, str):
        try:
            # Use strict=False to handle control characters
            return json.loads(data, strict=False)
        except json.JSONDecodeError as e:
            # Try to sanitize and fix invalid escape sequences
            try:
                import re
                sanitized = data
                # Remove control characters except \n and \t
                sanitized = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]', '', sanitized)
                # Fix invalid JSON escape sequences (e.g., \e, \a, \v, etc.)
                # Valid JSON escapes: \", \\, \/, \b, \f, \n, \r, \t, \uXXXX
                # Replace invalid \X with \\X (escaped backslash + letter)
                sanitized = re.sub(r'\\([^"\\/bfnrtu])', r'\\\\\1', sanitized)
                return json.loads(sanitized, strict=False)
            except Exception as e2:
                # Last resort: try to extract just the data without problematic escapes
                try:
                    # Replace all backslashes with escaped backslashes, then restore valid ones
                    sanitized = data.replace('\\', '\\\\')
                    sanitized = sanitized.replace('\\\\n', '\\n').replace('\\\\t', '\\t')
                    sanitized = sanitized.replace('\\\\r', '\\r').replace('\\\\"', '\\"')
                    sanitized = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]', '', sanitized)
                    return json.loads(sanitized, strict=False)
                except Exception as e3:
                    raise ValueError(f"Invalid JSON for {data_type}: {e}. Sanitization failed: {e2}. Last resort failed: {e3}")
    else:
        raise ValueError(f"Invalid data type for {data_type}: {type(data)}")


def _save_intermediate_json(data: Dict, prefix: str, db_path: str) -> str:
    """Save intermediate JSON output."""
    db_dir = Path(db_path).parent
    # Create directory if it doesn't exist
    db_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = db_dir / f"{prefix}_{timestamp}.json"
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    
    print(f"   [SAVE] JSON saved to: {output_path.absolute()}", flush=True, file=sys.stderr)
    return str(output_path.absolute())


def _ensure_dict_return(result: Dict, tool_name: str) -> Dict:
    """Ensure result is a dict for MCP compatibility."""
    if not isinstance(result, dict):
        return {"error": f"{tool_name} returned non-dict: {type(result)}"}
    return result


def _sanitize_text(text: str) -> str:
    """Sanitize text by removing control characters and fixing escape sequences."""
    if not text:
        return ""
    import re
    # Remove control characters except \n and \t
    sanitized = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]', '', text)
    # Replace problematic backslash sequences that aren't valid JSON escapes
    # This prevents JSON parsing errors later
    sanitized = sanitized.replace('\\', '\\\\')
    # Restore common valid escape sequences
    sanitized = sanitized.replace('\\\\n', '\\n').replace('\\\\t', '\\t')
    sanitized = sanitized.replace('\\\\r', '\\r')
    return sanitized


def _get_openai_client() -> Optional[OpenAI]:
    """Get OpenAI client instance with extended timeout and retries."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("[WARNING] OPENAI_API_KEY not set. LLM features will fail.", file=sys.stderr, flush=True)
        return None
    return OpenAI(
        api_key=api_key,
        timeout=120.0,  # 2 minute timeout per request
        max_retries=3   # Retry up to 3 times on connection errors
    )


# ============================================================================
# XML/JSON/Code Parsing (Reused from deterministic approach)
# ============================================================================

def _parse_sysml_xml(xml_path: str) -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """Parse SysML XML for requirements, traceability map, and architecture blocks."""
    xml_path = _normalize_path(xml_path)
    tree = ET.parse(xml_path)
    root = tree.getroot()

    requirements = []
    traceability_map = []
    architecture_blocks = []

    # Parse requirements
    for req in root.findall(".//requirement"):
        req_id = _sanitize_text(req.get('id', ''))
        # Name may be a child element <name>...</name> OR an XML attribute name="..."
        req_name_elem = req.find('name')
        req_name = _sanitize_text(req_name_elem.text if req_name_elem is not None else req.get('name', ''))
        req_text = req.find('text')
        req_type = _sanitize_text(req.get('type', 'functional'))

        requirements.append({
            "id": req_id,
            "name": req_name,
            "text": _sanitize_text(req_text.text if req_text is not None else ""),
            "type": req_type,
            "source": "SysML"
        })

        # Parse traceability mappings
        for trace in req.findall(".//trace"):
            traceability_map.append({
                "requirement_id": req_id,
                "component": _sanitize_text(trace.get('component', '')),
                "type": _sanitize_text(trace.get('type', 'satisfies'))
            })

    # Parse architecture blocks
    for block in root.findall(".//block"):
        block_id = _sanitize_text(block.get('id', ''))
        block_name = _sanitize_text(block.get('name', ''))

        # Get allocated requirements
        alloc_reqs_elem = block.find('allocatedRequirements')
        allocated_reqs = []
        if alloc_reqs_elem is not None and alloc_reqs_elem.text:
            allocated_reqs = [r.strip() for r in alloc_reqs_elem.text.split(',') if r.strip()]

        # Get interfaces
        interfaces = {}
        iface_elem = block.find('interfaces')
        if iface_elem is not None:
            interfaces['input'] = _sanitize_text(iface_elem.findtext('input', ''))
            interfaces['output'] = _sanitize_text(iface_elem.findtext('output', ''))

        architecture_blocks.append({
            "id": block_id,
            "name": block_name,
            "type": "architecture_block",
            "allocated_requirements": allocated_reqs,
            "interfaces": interfaces,
            "source": "SysML"
        })

    return requirements, traceability_map, architecture_blocks


def _parse_design_json(json_path: str) -> List[Dict]:
    """Parse design specification JSON."""
    json_path = _normalize_path(json_path)
    with open(json_path, 'r', encoding='utf-8') as f:
        design_data = json.load(f)

    design_elements = []

    # Handle old format: components and classes at top level
    for comp in design_data.get('components', []):
        design_elements.append({
            "id": f"design_comp_{_sanitize_text(comp.get('name', ''))}",
            "name": _sanitize_text(comp.get('name', '')),
            "type": "component",
            "description": _sanitize_text(comp.get('description', '')),
            "requirements": comp.get('requirements', [])
        })

    for cls in design_data.get('classes', []):
        design_elements.append({
            "id": f"design_class_{_sanitize_text(cls.get('name', ''))}",
            "name": _sanitize_text(cls.get('name', '')),
            "type": "class",
            "description": _sanitize_text(cls.get('description', '')),
            "requirements": cls.get('requirements', [])
        })

    # Handle new format: static_aspects and dynamic_aspects
    static = design_data.get('static_aspects', {})
    dynamic = design_data.get('dynamic_aspects', {})

    # Parse interfaces
    for iface in static.get('interfaces', []):
        name = iface.get('interface_name', '') or iface.get('name', '')
        design_elements.append({
            "id": f"design_iface_{_sanitize_text(name)}",
            "name": _sanitize_text(name),
            "type": "interface",
            "description": _sanitize_text(f"Component: {iface.get('component', '')}. Input: {iface.get('input', '')}. Output: {iface.get('output', '')}"),
            "requirements": []
        })

    # Parse data types (skip primitive constraint-only types)
    for dtype in static.get('data_types', []):
        name = dtype.get('name', '')
        dtype_type = dtype.get('type', '')
        fields = dtype.get('fields', None)
        dtype_range = dtype.get('range', '')
        
        # Skip simple constraint types UNLESS they have enumerated values (range field)
        # Enums are traceable even without fields
        if dtype_type in ['int', 'float', 'string'] and not fields and not dtype_range:
            continue
        
        # Build description with enum information
        desc_parts = [f"Type: {dtype.get('type', '')}"]
        if dtype_range:
            desc_parts.append(f"Enum values: {dtype_range}")
        if dtype.get('constraints'):
            desc_parts.append(f"Constraints: {dtype.get('constraints', '')}")
        
        design_elements.append({
            "id": f"design_dtype_{_sanitize_text(name)}",
            "name": _sanitize_text(name),
            "type": "data_type",
            "description": _sanitize_text(". ".join(desc_parts)),
            "requirements": [],
            "is_enum": bool(dtype_type == 'string' and dtype_range and not fields)
        })

    # Parse interactions
    for inter in dynamic.get('interactions', []):
        name = inter.get('name', '')
        design_elements.append({
            "id": f"design_inter_{_sanitize_text(name)}",
            "name": _sanitize_text(name),
            "type": "interaction",
            "description": _sanitize_text(inter.get('description', '')),
            "requirements": []
        })

    # Parse state transitions
    # NOTE: State transitions are kept in design for documentation,
    # but we don't create synthetic StateMachine elements for traceability.
    # The component itself (from interfaces/interactions) provides the traceable entity.
    # If actual state machine classes exist in code, they'll be traced via component name matching.

    return design_elements


def _is_traceable_class(name: str, base_names: List[str], design_names: List[str]) -> bool:
    """
    Return True only for classes that represent meaningful design elements.
    Filters out infrastructure types that don't need traceability:
      - Enums  (OperationType, ErrorCode, CalculationStatus …)
      - Pydantic / TypedDict data-transfer objects
      - Exception / Error classes
      - Internal state / config helpers not present in the design
    """
    _ENUM_BASES       = {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}
    _MODEL_BASES      = {"BaseModel", "TypedDict"}
    _EXCEPTION_BASES  = {"Exception", "BaseException", "Error", "ValueError", "RuntimeError"}
    _INTERNAL_SUFFIXES = ("State", "Config", "Settings", "Mixin", "Meta")

    if any(b in _ENUM_BASES for b in base_names):
        return False
    if any(b in _MODEL_BASES for b in base_names):
        return False
    if any(b in _EXCEPTION_BASES for b in base_names) or name.endswith(("Error", "Exception")):
        return False
    if any(name.endswith(s) for s in _INTERNAL_SUFFIXES) and name not in design_names:
        return False
    return True


def _is_traceable_function(name: str) -> bool:
    """
    Return True only for public functions/methods that implement design behaviour.
    Filters out:
      - Private / dunder methods  (_ prefix or __ prefix)
      - Constructors (__init__)
      - Common lifecycle helpers (reset, clear, setup, teardown)
      - Validators (validate_*)
      - Entry-point (main)
    """
    if name.startswith("_"):          # covers _foo, __init__, __str__, etc.
        return False
    if name in ("main", "reset", "clear", "setup", "teardown"):
        return False
    if name.startswith("validate_"):
        return False
    return True


def _parse_python_code(code_dir: str, design_elements: Optional[List[Dict]] = None) -> List[Dict]:
    """
    Parse Python source files and return only traceable code elements.

    Non-traceable elements (Enums, DTOs, private methods, etc.) are silently
    skipped at this stage so that the database and LLM batches contain only
    meaningful, design-relevant items.

    Args:
        code_dir:        Root directory to scan recursively for *.py files.
        design_elements: Optional list of design element dicts (used to distinguish
                         internal state classes from design-mapped ones).
    """
    code_dir = _normalize_path(code_dir)
    design_names: List[str] = [d.get("name", "") for d in (design_elements or [])]
    code_elements: List[Dict] = []
    skipped = 0

    def _extract_method_calls(node) -> List[str]:
        """Extract cross-component method-call patterns (obj.method())."""
        calls = []
        for child in ast.walk(node):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute):
                call_parts: List[str] = []
                current = child.func
                while isinstance(current, ast.Attribute):
                    call_parts.insert(0, current.attr)
                    current = current.value
                if isinstance(current, ast.Name):
                    call_parts.insert(0, current.id)
                    pattern = ".".join(call_parts)
                    if not pattern.startswith("_"):
                        calls.append(pattern)
        return calls[:10]

    def _extract_traceability_tag(node, source_lines: List[str]) -> str:
        """Return docstring if present; otherwise fall back to an inline # REQ_REF comment."""
        ds = ast.get_docstring(node)
        if ds:
            return ds
        # Fallback: scan the first 6 source lines after the def/class header for a
        # comment that carries a traceability tag (# REQ_REF … or # … XX-NN pattern).
        start = node.lineno  # 1-based; body starts at lineno + 1 typically
        for i in range(start, min(start + 7, len(source_lines) + 1)):
            stripped = source_lines[i - 1].strip()
            if stripped.startswith("#") and re.search(r"REQ_REF|[A-Z]{2}-\d+", stripped):
                return stripped.lstrip("#").strip()
        return ""

    for py_file in Path(code_dir).rglob("*.py"):
        if "__pycache__" in str(py_file):
            continue

        try:
            code = py_file.read_text(encoding="utf-8")
            tree = ast.parse(code)
            source_lines = code.splitlines()
            rel_file = str(py_file.relative_to(code_dir))

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    # Collect base class names for filtering
                    base_names: List[str] = []
                    for base in node.bases:
                        if isinstance(base, ast.Name):
                            base_names.append(base.id)
                        elif isinstance(base, ast.Attribute):
                            base_names.append(base.attr)

                    if not _is_traceable_class(node.name, base_names, design_names):
                        skipped += 1
                        continue

                    code_elements.append({
                        "id": f"code_{rel_file}_{node.name}_{node.lineno}".replace("/", "_").replace(".", "_"),
                        "name": _sanitize_text(node.name),
                        "type": "class",
                        "file": rel_file,
                        "line_number": node.lineno,
                        "docstring": _sanitize_text(_extract_traceability_tag(node, source_lines)),
                        "method_calls": _extract_method_calls(node),
                    })

                elif isinstance(node, ast.FunctionDef):
                    if not _is_traceable_function(node.name):
                        skipped += 1
                        continue

                    code_elements.append({
                        "id": f"code_{rel_file}_{node.name}_{node.lineno}".replace("/", "_").replace(".", "_"),
                        "name": _sanitize_text(node.name),
                        "type": "function",
                        "file": rel_file,
                        "line_number": node.lineno,
                        "docstring": _sanitize_text(_extract_traceability_tag(node, source_lines)),
                        "method_calls": _extract_method_calls(node),
                    })

        except Exception as e:
            print(f"[WARNING] Failed to parse {py_file}: {e}", file=sys.stderr)
            continue

    print(f"   [PARSE] {len(code_elements)} traceable code elements ({skipped} infrastructure elements skipped)",
          flush=True, file=sys.stderr)
    return code_elements
    
    return code_elements


# ============================================================================
# LLM Semantic Traceability Generation
# ============================================================================

def _llm_generate_semantic_links(
    requirements: List[Dict],
    design_elements: List[Dict],
    code_elements: List[Dict],
    model: str = "gpt-4o"
) -> List[Dict[str, Any]]:
    """
    CODE-CENTRIC APPROACH: Analyze code elements and find which requirements they implement.

    This reverses the traditional approach because:
    1. Code behavior is CONCRETE and observable
    2. LLM can analyze what a function DOES more reliably
    3. Prevents hallucinating non-existent code element names
    4. Requirements are provided as a fixed list to select from (no hallucination)
    """
    client = _get_openai_client()
    if not client:
        print("   [LLM ERROR] OpenAI client not available", flush=True, file=sys.stderr)
        return []

    all_links = []

    # Build requirement lookup for validation
    req_ids = {req.get('id', ''): req for req in requirements}
    valid_req_ids = set(req_ids.keys())

    # Build code element lookup for validation
    code_names = {elem.get('name', ''): elem for elem in code_elements}
    valid_code_names = set(code_names.keys())

    print(f"   [LLM] CODE-CENTRIC ANALYSIS", flush=True, file=sys.stderr)
    print(f"   [LLM] Analyzing {len(code_elements)} code elements against {len(requirements)} requirements", flush=True, file=sys.stderr)

    # Prepare requirements summary for LLM (this is the FIXED list to select from)
    req_summary = []
    for req in requirements:
        req_summary.append({
            "id": req.get("id", ""),
            "name": req.get("name", ""),
            "text": str(req.get("text", ""))[:200]
        })

    # Code elements are already filtered at parse time — use them all
    significant_code = code_elements
    print(f"   [LLM] Analyzing {len(significant_code)} traceable code elements", flush=True, file=sys.stderr)

    # Process code elements in batches
    BATCH_SIZE = 10
    for batch_idx in range(0, len(significant_code), BATCH_SIZE):
        batch = significant_code[batch_idx:batch_idx + BATCH_SIZE]
        batch_num = batch_idx // BATCH_SIZE + 1
        total_batches = (len(significant_code) + BATCH_SIZE - 1) // BATCH_SIZE

        print(f"   [LLM] Processing batch {batch_num}/{total_batches} ({len(batch)} code elements)", flush=True, file=sys.stderr)

        # Prepare code elements for this batch
        code_batch = []
        for elem in batch:
            code_batch.append({
                "name": elem.get("name", ""),
                "type": elem.get("type", ""),
                "file": elem.get("file", ""),
                "docstring": str(elem.get("docstring", ""))[:300]
            })

        # CODE-CENTRIC PROMPT: Ask LLM what requirements each code element implements
        prompt = f"""You are a software traceability expert. Your task is to analyze CODE ELEMENTS and determine which REQUIREMENTS they implement.

AVAILABLE REQUIREMENTS (you MUST only use IDs from this list):
{json.dumps(req_summary, indent=2)}

CODE ELEMENTS TO ANALYZE:
{json.dumps(code_batch, indent=2)}

YOUR TASK:
For EACH code element above, determine which requirement(s) it implements based on:

1. **FUNCTIONAL ANALYSIS**: What does this code DO?
   - A function named "add" that sums two numbers implements an "addition" requirement
   - A function that checks "operand2 == 0" implements "division by zero handling"

2. **DOCSTRING ANALYSIS**: What does the docstring say?
   - Look for explicit requirement references
   - Look for descriptions of functionality

3. **NAMING ANALYSIS**: What does the name suggest?
   - "CalculationEngine" suggests it implements calculation-related requirements
   - "handle_error" suggests it implements error handling requirements

CRITICAL RULES:
- You MUST ONLY use requirement IDs from the AVAILABLE REQUIREMENTS list above
- Do NOT invent or guess requirement IDs
- If a code element doesn't clearly implement any requirement, skip it
- One code element can implement MULTIPLE requirements
- Be thorough: if code contributes to a requirement (even indirectly), include it

Return a JSON object with a "links" array. Each link:
{{
  "code_name": "<exact name from CODE ELEMENTS>",
  "code_type": "<class or function>",
  "requirement_id": "<exact ID from AVAILABLE REQUIREMENTS>",
  "requirement_name": "<name from AVAILABLE REQUIREMENTS>",
  "reasoning": "<1-2 sentences explaining WHY this code implements this requirement>",
  "confidence": <0.0-1.0>
}}

Confidence guidelines:
- 0.90-1.0: Direct implementation (code's primary purpose is this requirement)
- 0.75-0.89: Strong contribution (code significantly supports this requirement)
- 0.60-0.74: Supporting role (code helps implement this requirement)
- 0.40-0.59: Indirect contribution (code may be used by requirement implementation)

Example response:
{{"links": [
  {{"code_name": "add", "code_type": "function", "requirement_id": "FR-01", "requirement_name": "Addition", "reasoning": "Function 'add' takes two operands and returns their sum, directly implementing the addition requirement", "confidence": 0.95}},
  {{"code_name": "CalculationEngine", "code_type": "class", "requirement_id": "FR-01", "requirement_name": "Addition", "reasoning": "Main calculation class that coordinates arithmetic operations including addition", "confidence": 0.80}},
  {{"code_name": "CalculationEngine", "code_type": "class", "requirement_id": "FR-02", "requirement_name": "Subtraction", "reasoning": "Main calculation class that coordinates arithmetic operations including subtraction", "confidence": 0.80}}
]}}

Analyze each code element carefully and return ALL valid links."""

        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_completion_tokens=4000,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            links = result.get("links", [])

            # Validate and transform links
            valid_count = 0
            invalid_count = 0

            for link in links:
                code_name = link.get("code_name", "")
                req_id = link.get("requirement_id", "")

                # VALIDATION: Check that both code element and requirement exist
                if code_name not in valid_code_names:
                    invalid_count += 1
                    continue  # Skip hallucinated code names

                if req_id not in valid_req_ids:
                    invalid_count += 1
                    continue  # Skip hallucinated requirement IDs

                # Transform to standard link format
                req = req_ids[req_id]
                validated_link = {
                    "source_type": "requirement",
                    "source_id": req_id,
                    "source_name": req.get("name", "") or link.get("requirement_name", ""),
                    "target_type": link.get("code_type", "function"),
                    "target_id": code_name,
                    "target_name": code_name,
                    "link_type": "requirement_to_code",
                    "llm_confidence": link.get("confidence", 0.5),
                    "llm_reasoning": link.get("reasoning", ""),
                    "verification_status": "PENDING"
                }
                all_links.append(validated_link)
                valid_count += 1

            if invalid_count > 0:
                print(f"   [LLM] Batch {batch_num}: {valid_count} valid, {invalid_count} rejected (hallucinations)", flush=True, file=sys.stderr)

        except Exception as e:
            print(f"   [LLM ERROR] Batch {batch_num} failed: {e}", flush=True, file=sys.stderr)
            continue

    # Deduplicate links (same source_id + target_name)
    seen = set()
    unique_links = []
    for link in all_links:
        key = (link.get("source_id"), link.get("target_name"))
        if key not in seen:
            seen.add(key)
            unique_links.append(link)

    print(f"   [LLM] Generated {len(unique_links)} unique candidate links (after deduplication)", flush=True, file=sys.stderr)
    return unique_links


def _llm_generate_arch_to_design_links(
    architecture_blocks: List[Dict],
    design_elements: List[Dict],
    model: str = "gpt-4o"
) -> List[Dict[str, Any]]:
    """
    Use LLM to analyze semantic relationships between architecture blocks and design elements.

    This goes beyond simple name matching by understanding:
    1. Functional responsibilities described in architecture
    2. Design patterns and component relationships
    3. Semantic similarity even when names differ
    """
    client = _get_openai_client()
    if not client:
        print("   [LLM ERROR] OpenAI client not available for arch-design analysis", flush=True, file=sys.stderr)
        return []

    if not architecture_blocks or not design_elements:
        return []

    all_links = []

    # Build lookups for validation
    arch_ids = {arch.get('id', ''): arch for arch in architecture_blocks}
    valid_arch_ids = set(arch_ids.keys())
    design_ids = {d.get('id', ''): d for d in design_elements}
    valid_design_ids = set(design_ids.keys())

    print(f"   [LLM] ARCHITECTURE → DESIGN ANALYSIS", flush=True, file=sys.stderr)
    print(f"   [LLM] Analyzing {len(architecture_blocks)} architecture blocks against {len(design_elements)} design elements", flush=True, file=sys.stderr)

    # Prepare architecture summary
    arch_summary = []
    for arch in architecture_blocks:
        arch_summary.append({
            "id": arch.get("id", ""),
            "name": arch.get("name", ""),
            "description": str(arch.get("description", ""))[:200],
            "allocated_requirements": arch.get("allocated_requirements", [])
        })

    # Prepare design summary
    design_summary = []
    for design in design_elements:
        design_summary.append({
            "id": design.get("id", ""),
            "name": design.get("name", ""),
            "type": design.get("type", ""),
            "description": str(design.get("description", ""))[:200]
        })

    # Process in batches if needed
    BATCH_SIZE = 20
    for batch_idx in range(0, len(design_elements), BATCH_SIZE):
        batch = design_summary[batch_idx:batch_idx + BATCH_SIZE]
        batch_num = batch_idx // BATCH_SIZE + 1
        total_batches = (len(design_elements) + BATCH_SIZE - 1) // BATCH_SIZE

        prompt = f"""You are a software architecture expert. Analyze the relationships between ARCHITECTURE BLOCKS and DESIGN ELEMENTS.

ARCHITECTURE BLOCKS (high-level system components):
{json.dumps(arch_summary, indent=2)}

DESIGN ELEMENTS (detailed design specifications):
{json.dumps(batch, indent=2)}

YOUR TASK:
For each DESIGN ELEMENT, determine which ARCHITECTURE BLOCK(S) it implements or refines.

Consider:
1. **Functional Mapping**: Does the design element implement functionality described in the architecture block?
2. **Naming Patterns**: Do names suggest a relationship (e.g., "SensorBlock" → "SensorStateMachine")?
3. **Allocated Requirements**: If both trace to the same requirements, they are likely related.
4. **Component Hierarchy**: Is the design element a detailed specification of the architecture block?

RULES:
- Only use IDs from the provided lists
- One design element can map to multiple architecture blocks
- Only include links where there's a clear relationship

Return JSON with "links" array:
{{"links": [
  {{"arch_id": "<id>", "arch_name": "<name>", "design_id": "<id>", "design_name": "<name>", "reasoning": "<why they're related>", "confidence": <0.0-1.0>}}
]}}"""

        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_completion_tokens=4000,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            links = result.get("links", [])

            for link in links:
                arch_id = link.get("arch_id", "")
                design_id = link.get("design_id", "")

                if arch_id not in valid_arch_ids or design_id not in valid_design_ids:
                    continue

                validated_link = {
                    "source_type": "architecture_block",
                    "source_id": arch_id,
                    "source_name": link.get("arch_name", ""),
                    "target_type": "design_element",
                    "target_id": design_id,
                    "target_name": link.get("design_name", ""),
                    "link_type": "architecture_to_design",
                    "llm_confidence": link.get("confidence", 0.5),
                    "llm_reasoning": link.get("reasoning", ""),
                    "verification_status": "LLM_GENERATED"
                }
                all_links.append(validated_link)

        except Exception as e:
            print(f"   [LLM ERROR] Arch-Design batch {batch_num} failed: {e}", flush=True, file=sys.stderr)
            continue

    # Deduplicate
    seen = set()
    unique_links = []
    for link in all_links:
        key = (link.get("source_id"), link.get("target_id"))
        if key not in seen:
            seen.add(key)
            unique_links.append(link)

    print(f"   [LLM] Generated {len(unique_links)} architecture→design links", flush=True, file=sys.stderr)
    return unique_links


def _add_deterministic_datatype_links(
    design_elements: List[Dict],
    code_elements: List[Dict],
    seen_keys: set
) -> List[Dict[str, Any]]:
    """
    Add deterministic links for data types → classes with exact name matches.
    
    This catches cases where LLM missed obvious data_type to class mappings.
    Example: design data_type "NumericKeyPress" → code class "NumericKeyPress"
    """
    deterministic_links = []
    
    # Build code class name lookup
    code_classes = {}
    for code_elem in code_elements:
        if code_elem.get("type") == "class":
            name = code_elem.get("name", "")
            code_classes[name] = code_elem
    
    # Find data_type design elements
    for design_elem in design_elements:
        if design_elem.get("type") != "data_type":
            continue
            
        design_name = design_elem.get("name", "")
        design_id = design_elem.get("id", "")
        
        # Check for exact name match with code class
        if design_name in code_classes:
            key = (design_id, design_name)
            
            # Skip if LLM already created this link
            if key in seen_keys:
                continue
            
            # Add deterministic link
            deterministic_links.append({
                "source_type": "design_element",
                "source_id": design_id,
                "source_name": design_name,
                "target_type": "class",
                "target_id": design_name,
                "target_name": design_name,
                "link_type": "design_to_code",
                "llm_confidence": 0.98,  # High confidence for exact name match
                "llm_reasoning": f"Deterministic: Design data type '{design_name}' implemented as class '{design_name}' (exact name match)",
                "verification_status": "DETERMINISTIC"
            })
            seen_keys.add(key)
    
    return deterministic_links


def _llm_generate_code_to_test_links(
    code_elements: List[Dict],
    test_results: List[Dict],
    model: str = "gpt-4o"
) -> List[Dict[str, Any]]:
    """
    Use LLM to link source code elements directly to unit tests that test them.
    The LLM reasons from code element names/files and test names without using requirements.
    """
    client = _get_openai_client()
    if not client:
        print("   [LLM ERROR] OpenAI client not available for code↔test analysis", flush=True, file=sys.stderr)
        return []

    if not code_elements or not test_results:
        return []

    # Prepare inputs
    code_summary = [
        {"name": c.get("name", ""), "type": c.get("type", ""), "file": c.get("file", ""),
         "docstring": str(c.get("docstring", ""))[:150]}
        for c in code_elements
    ]
    # Unique test names with status
    test_summary = [
        {"test_name": t.get("test_name", ""), "status": t.get("status", "")}
        for t in test_results
    ]
    valid_code_names = {c["name"] for c in code_summary}
    valid_test_names = {t["test_name"] for t in test_summary}

    prompt = f"""You are a software traceability expert. Determine which unit tests directly test which source code elements.

SOURCE CODE ELEMENTS:
{json.dumps(code_summary, indent=2)}

UNIT TESTS:
{json.dumps(test_summary, indent=2)}

TASK:
For each source code element, identify which unit tests directly test it.
Base your reasoning purely on:
- Test name semantics (e.g. test_compute_addition → ArithmeticEngine's compute/addition logic)
- Code element name and file (e.g. ArithmeticEngine in arithmetic_engine.py)
- Code element type (class vs function)

Return JSON array:
[
  {{
    "code_element_name": "<exact name from CODE ELEMENTS>",
    "test_name": "<exact test_name from UNIT TESTS>",
    "llm_reasoning": "<brief 1-sentence explanation>"
  }},
  ...
]

Rules:
- Only use code_element_name values that exactly match names in CODE ELEMENTS
- Only use test_name values that exactly match test_name in UNIT TESTS
- A test can map to multiple code elements (e.g. a class and one of its methods)
- Only include links you are confident about
- Return only the JSON array, no commentary
"""

    print(f"   [LLM] CODE ↔ TEST ANALYSIS: {len(code_summary)} code elements, {len(test_summary)} tests", flush=True, file=sys.stderr)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=4000,
        )
        raw = response.choices[0].message.content.strip()
        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()
        parsed = json.loads(raw)

        # Validate output
        valid_links = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            cname = item.get("code_element_name", "")
            tname = item.get("test_name", "")
            if cname in valid_code_names and tname in valid_test_names:
                valid_links.append({
                    "code_element_name": cname,
                    "test_name": tname,
                    "llm_reasoning": str(item.get("llm_reasoning", ""))[:300]
                })

        print(f"   [LLM] Code↔Test: {len(valid_links)} valid links from {len(parsed)} LLM suggestions", flush=True, file=sys.stderr)
        return valid_links

    except Exception as e:
        print(f"   [WARNING] LLM code↔test analysis failed: {e}", flush=True, file=sys.stderr)
        return []


def _llm_generate_design_to_code_links(
    design_elements: List[Dict],
    code_elements: List[Dict],
    model: str = "gpt-4o"
) -> List[Dict[str, Any]]:
    """
    Use LLM to analyze semantic relationships between design elements and code.

    This understands:
    1. How design specifications map to code implementations
    2. State machines → class implementations
    3. Interfaces → class/function implementations
    4. Design patterns in code
    """
    client = _get_openai_client()
    if not client:
        print("   [LLM ERROR] OpenAI client not available for design-code analysis", flush=True, file=sys.stderr)
        return []

    if not design_elements or not code_elements:
        return []

    all_links = []

    # Build lookups
    design_ids = {d.get('id', ''): d for d in design_elements}
    valid_design_ids = set(design_ids.keys())
    code_names = {c.get('name', ''): c for c in code_elements}
    valid_code_names = set(code_names.keys())

    print(f"   [LLM] DESIGN → CODE ANALYSIS", flush=True, file=sys.stderr)
    print(f"   [LLM] Analyzing {len(design_elements)} design elements against {len(code_elements)} code elements", flush=True, file=sys.stderr)

    # Prepare design summary
    design_summary = []
    for design in design_elements:
        design_summary.append({
            "id": design.get("id", ""),
            "name": design.get("name", ""),
            "type": design.get("type", ""),
            "description": str(design.get("description", ""))[:200]
        })

    # Code elements are already filtered at parse time — use them directly
    significant_code = []
    for elem in code_elements:
        code_info = {
            "name": elem.get("name", ""),
            "type": elem.get("type", ""),
            "file": elem.get("file", ""),
            "docstring": str(elem.get("docstring", ""))[:200]
        }
        method_calls = elem.get("method_calls", [])
        if method_calls:
            code_info["method_calls"] = method_calls
        significant_code.append(code_info)

    # Process code elements in batches
    BATCH_SIZE = 15
    for batch_idx in range(0, len(significant_code), BATCH_SIZE):
        batch = significant_code[batch_idx:batch_idx + BATCH_SIZE]
        batch_num = batch_idx // BATCH_SIZE + 1
        total_batches = (len(significant_code) + BATCH_SIZE - 1) // BATCH_SIZE

        prompt = f"""You are a software design expert. Analyze how CODE ELEMENTS implement DESIGN SPECIFICATIONS.

DESIGN ELEMENTS (specifications to implement):
{json.dumps(design_summary, indent=2)}
CODE ELEMENTS (implementations):
{json.dumps(batch, indent=2)}

YOUR TASK:
For each CODE ELEMENT, determine which DESIGN ELEMENT(S) it implements.

Pattern Recognition:
1. **Interfaces**: Design interfaces implemented by classes with similar names/functionality
2. **Interactions** (CRITICAL): Cross-component method calls implementing message flows
   - Look for method_calls arrays showing patterns like: disp.render_from_result(), eng.calculate()
   - Example: Design "ResultDisplayInteraction" (ArithmeticEngine → DisplayUnit) implemented by code showing display.render_from_result(result)
   - Cross-component communication appears as: instance.method(data)
3. **Data Types with Fields**: Design data_type → Code class (match by name)
4. **Enum Types** (NEW): Design data_type with "is_enum": true → Code Enum class
   - Example: Design "ErrorCode" (is_enum: true, "Enum values: ERROR_INVALID_INPUT, ...") → Code class "ErrorCode(str, Enum)"
   - Look for EXACT name matches between design enum type and code class name
5. **Components**: Design components implemented as code classes/functions
6. **State Machines**: Design state machines implemented as classes

EXCLUSIONS (already filtered out):
- Private functions (_function_name)
- Validators (validate_*)
- Constructors (__init__)
- Application entry points (main)

RULES:
- Only use IDs/names from provided lists
- One code element can implement multiple design elements
- Focus on clear implementation relationships
- Enum types: Use exact name matching with high confidence (0.95+)
- Pay special attention to Interaction-type elements (type: "sequence", "conditional")

Return JSON:
{{"links": [
  {{"design_id": "<id>", "design_name": "<name>", "code_type": "<class/function>", "code_name": "<name>", "reasoning": "<1-2 sentences>", "confidence": <0.0-1.0>}}
]}}"""

        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_completion_tokens=4000,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            links = result.get("links", [])

            for link in links:
                design_id = link.get("design_id", "")
                code_name = link.get("code_name", "")

                if design_id not in valid_design_ids or code_name not in valid_code_names:
                    continue

                validated_link = {
                    "source_type": "design_element",
                    "source_id": design_id,
                    "source_name": link.get("design_name", ""),
                    "target_type": link.get("code_type", "class"),
                    "target_id": code_name,
                    "target_name": code_name,
                    "link_type": "design_to_code",
                    "llm_confidence": link.get("confidence", 0.5),
                    "llm_reasoning": link.get("reasoning", ""),
                    "verification_status": "LLM_GENERATED"
                }
                all_links.append(validated_link)

        except Exception as e:
            print(f"   [LLM ERROR] Design-Code batch {batch_num} failed: {e}", flush=True, file=sys.stderr)
            continue

    # Deduplicate
    seen = set()
    unique_links = []
    for link in all_links:
        key = (link.get("source_id"), link.get("target_name"))
        if key not in seen:
            seen.add(key)
            unique_links.append(link)

    print(f"   [LLM] Generated {len(unique_links)} design→code links", flush=True, file=sys.stderr)
    
    # Add deterministic data type → class name matching (post-LLM enhancement)
    datatype_links = _add_deterministic_datatype_links(design_elements, code_elements, seen)
    unique_links.extend(datatype_links)
    print(f"   [DET] Added {len(datatype_links)} deterministic data type→class links", flush=True, file=sys.stderr)
    
    return unique_links


# ============================================================================
# Deterministic Verification
# ============================================================================

def _deterministic_verify_link(
    link: Dict[str, Any],
    requirements: List[Dict],
    design_elements: List[Dict],
    code_elements: List[Dict],
    traceability_map: List[Dict]
) -> Dict[str, Any]:
    """
    Verify an LLM-suggested link using deterministic methods + LLM confidence.

    ENHANCED: Now includes LLM confidence as evidence and semantic operation matching.
    Returns verification result with evidence and confidence modifier.
    """
    evidence = []
    verification_score = 0  # 0-100

    source_id = link.get("source_id", "")
    target_id = link.get("target_id", "")
    target_name = link.get("target_name", "")
    target_type = link.get("target_type", "")
    llm_confidence = link.get("llm_confidence", 0)
    target_lower = (target_id + " " + target_name).lower()

    # Get requirement details
    req = next((r for r in requirements if r.get("id") == source_id), None)
    req_text_lower = ""
    req_name_lower = ""
    if req:
        req_name_lower = req.get("name", "").lower()
        req_text_lower = req.get("text", "").lower()

    # Get code element docstring
    code_docstring = ""
    if target_type in ["class", "function"]:
        for code_elem in code_elements:
            if code_elem.get("name", "").lower() == target_id.lower():
                code_docstring = code_elem.get("docstring", "").lower()
                break

    # =========================================================================
    # CHECK 1: Explicit traceability tag in code docstring (40 points)
    # =========================================================================
    if target_type in ["class", "function"] and code_docstring:
        req_pattern = r'satisfies requirements:\s*\[([^\]]+)\]'
        matches = re.findall(req_pattern, code_docstring, re.IGNORECASE)

        for match in matches:
            req_ids = [r.strip() for r in match.split(",")]
            if source_id in req_ids:
                evidence.append("[OK] Explicit requirement tag in docstring")
                verification_score += 40
                break

        # Also check for inline requirement comments
        if source_id.lower() in code_docstring:
            evidence.append("[OK] Requirement ID mentioned in docstring")
            verification_score += 20

    # =========================================================================
    # CHECK 2: Name-based semantic matching (20 points)
    # =========================================================================
    if req:
        # Extract key words from requirement
        req_words = set(re.findall(r'\b\w{4,}\b', req_name_lower + " " + req_text_lower))
        target_words = set(re.findall(r'\b\w{4,}\b', target_lower))
        common_words = req_words & target_words

        if len(common_words) >= 3:
            evidence.append(f"[OK] Strong name similarity: {', '.join(list(common_words)[:3])}")
            verification_score += 20
        elif len(common_words) >= 2:
            evidence.append(f"[-] Moderate name similarity: {', '.join(common_words)}")
            verification_score += 10

    # =========================================================================
    # CHECK 3: Explicit mapping in traceability_map from XML (30 points)
    # =========================================================================
    for trace in traceability_map:
        if trace.get("requirement_id") == source_id:
            component = trace.get("component", "").lower()
            if component in target_lower or target_lower in component:
                evidence.append("[OK] Explicit mapping in requirements XML")
                verification_score += 30
                break

    # =========================================================================
    # CHECK 4: Design specification mapping (25 points)
    # =========================================================================
    for design_elem in design_elements:
        elem_name = design_elem.get("name", "").lower()
        if elem_name == target_id.lower() or elem_name == target_name.lower():
            elem_reqs = design_elem.get("requirements", [])
            if isinstance(elem_reqs, list) and source_id in elem_reqs:
                evidence.append("[OK] Design spec explicitly maps requirement")
                verification_score += 25
                break
            elif isinstance(elem_reqs, str) and source_id in elem_reqs:
                evidence.append("[OK] Design spec mentions requirement")
                verification_score += 15
                break

    # =========================================================================
    # CHECK 5: File path/name convention (15 points)
    # =========================================================================
    if target_type in ["class", "function"]:
        for code_elem in code_elements:
            if code_elem.get("name", "").lower() == target_id.lower():
                file_path = code_elem.get("file", "").lower()
                if source_id.lower() in file_path:
                    evidence.append("[OK] Requirement ID in file path")
                    verification_score += 15
                break

    # =========================================================================
    # CHECK 6: LLM Confidence as Evidence 
    # High LLM confidence indicates strong semantic understanding
    # =========================================================================
    if llm_confidence >= 0.90:
        evidence.append(f"[OK] Very high LLM confidence ({llm_confidence:.0%})")
        verification_score += 30
    elif llm_confidence >= 0.80:
        evidence.append(f"[OK] High LLM confidence ({llm_confidence:.0%})")
        verification_score += 20
    elif llm_confidence >= 0.70:
        evidence.append(f"[-] Good LLM confidence ({llm_confidence:.0%})")
        verification_score += 10

    # =========================================================================
    # CHECK 7: Semantic Operation Matching
    # Match operation keywords between requirement and code
    # =========================================================================
    if req and code_docstring:
        # Operation keywords that indicate functional behavior
        operations = [
            'add', 'addition', 'sum', 'plus',
            'subtract', 'subtraction', 'minus', 'difference',
            'multiply', 'multiplication', 'product', 'times',
            'divide', 'division', 'quotient',
            'calculate', 'compute', 'arithmetic',
            'error', 'exception', 'handle', 'invalid', 'zero',
            'validate', 'check', 'verify',
            'input', 'output', 'display', 'result',
            'operand', 'operator', 'operation'
        ]

        req_combined = req_name_lower + " " + req_text_lower
        req_ops = set(op for op in operations if op in req_combined)
        doc_ops = set(op for op in operations if op in code_docstring)

        # Also check target name for operations
        name_ops = set(op for op in operations if op in target_lower)
        doc_ops = doc_ops | name_ops

        matching_ops = req_ops & doc_ops
        if len(matching_ops) >= 2:
            evidence.append(f"[OK] Strong semantic match: {', '.join(list(matching_ops)[:3])}")
            verification_score += 25
        elif len(matching_ops) == 1:
            evidence.append(f"[-] Semantic operation match: {list(matching_ops)[0]}")
            verification_score += 15

    # =========================================================================
    # Determine verification status (adjusted thresholds)
    # =========================================================================
    if verification_score >= 40:  # Lowered from 50
        status = "CONFIRMED"
    elif verification_score >= 20:  # Lowered from 25
        status = "UNCERTAIN"
    else:
        status = "REJECTED"

    if not evidence:
        evidence.append("[X] No deterministic evidence found")

    return {
        "status": status,
        "evidence": evidence,
        "verification_score": verification_score,
        "confidence_modifier": verification_score / 100.0
    }


def _calculate_final_confidence(llm_confidence: float, verification_status: str, verification_score: int) -> float:
    """Combine LLM confidence with deterministic verification."""
    if verification_status == "CONFIRMED":
        # Strong deterministic evidence - boost confidence
        return min(1.0, llm_confidence * 0.3 + verification_score / 100.0 * 0.7)
    elif verification_status == "REJECTED":
        # No evidence - likely hallucination
        return max(0.0, llm_confidence * 0.1)
    else:  # UNCERTAIN
        # Some evidence but not strong
        return (llm_confidence * 0.5 + verification_score / 100.0 * 0.5)


# ============================================================================
# Open Gap Analysis — Dispatcher + Specialist Pattern
# ============================================================================

_GAP_SEVERITY = {
    # Code element gaps
    "Missing Design Element":          "HIGH",
    "Annotation Error":                "MEDIUM",
    # Requirement gaps
    "No Requirement Coverage":         "HIGH",   # req has no arch/design/code chain at all
    "Missing Architecture Allocation": "HIGH",   # req not allocated to any arch block
    # Architecture block gaps
    "No Design Refinement":            "HIGH",   # arch block has no design elements
    # Design element gaps
    "No Code Implementation":          "HIGH",   # design element has no code
    "Name Mismatch":                   "MEDIUM",
    # Shared across types
    "Partial Chain Broken":            "MEDIUM",
    "LLM Suggested but Rejected":      "MEDIUM",
    "LLM Never Suggested":             "LOW",
    "Below Confidence Threshold":      "LOW",
    "Completely Untraced":             "HIGH",
}



def _detect_annotation_error(code_elem: Dict, db_path: str) -> bool:
    """Return True if the source file has a # REQ_REF comment near the function
    definition but no proper docstring — indicating an annotation format error."""
    try:
        rel_file = code_elem.get("file", "")
        line_no = code_elem.get("line_number", 0)
        if not rel_file or not line_no:
            return False
        # Infer source base: DB lives at .../out/traceability_llm/; code at .../out/generated_code/
        from pathlib import Path
        db_dir = Path(db_path).parent
        candidates = [
            db_dir.parent / "generated_code" / rel_file,
            db_dir.parent / rel_file,
            Path(rel_file),
        ]
        src_path = next((p for p in candidates if p.exists()), None)
        if src_path is None:
            return False
        lines = src_path.read_text(encoding="utf-8", errors="replace").splitlines()
        # Check 5 lines after the def line for # REQ_REF or # req ref patterns
        snippet = lines[line_no : line_no + 6]
        import re as _re
        for ln in snippet:
            stripped = ln.strip()
            if stripped.startswith("#") and _re.search(r"REQ_REF|[A-Z]{2}-\d+", stripped):
                return True
    except Exception:
        pass
    return False


def _diagnose_code_gap(code_elem: Dict, pipeline_data: Dict) -> Dict:
    """Specialist: classify why a code element has no backward traceability chain."""
    code_name = code_elem.get("name", "")
    code_file = code_elem.get("file", "")
    docstring  = code_elem.get("docstring", "")
    final_links     = pipeline_data["final_links"]
    design_to_code  = pipeline_data["design_to_code"]

    root_causes: list = []
    explanations: list = []
    actions: list = []

    # 1. Missing Design Element
    all_code_targets = {name for targets in design_to_code.values() for name in targets}
    if code_name not in all_code_targets:
        root_causes.append("Missing Design Element")
        explanations.append(
            f"No design element in the spec maps to '{code_name}'. "
            "It may have been implemented without a corresponding design artifact."
        )
        actions.append("Add a design element (interaction or interface operation) for this function in the detailed design spec.")

    # 2. Annotation Error vs missing annotation
    if not docstring or len(docstring.strip()) < 10:
        db_path = pipeline_data.get("db_path", "")
        if db_path and _detect_annotation_error(code_elem, db_path):
            root_causes.append("Annotation Error")
            explanations.append(
                f"'{code_name}' has its traceability tag in a # comment. "
                "The parser uses ast.get_docstring() which only reads string literals, not comments."
            )
            actions.append(f"Convert the # REQ_REF comment in '{code_file}' to a proper \"\"\"docstring\"\"\".")
        else:
            root_causes.append("Annotation Error")
            explanations.append(
                f"'{code_name}' has no docstring containing a traceability tag (REQ_REF or similar)."
            )
            actions.append(f"Add a docstring with REQ_REF: <req-id> to '{code_name}' in '{code_file}'.")

    # 3. LLM suggestion status
    links_for_elem = [
        l for l in final_links
        if l.get("target_name") == code_name or l.get("target_id") == code_name
    ]
    llm_links = [l for l in links_for_elem if not l.get("llm_missed", False)]
    if not root_causes:  # only add LLM reasons if no structural gap found
        if not llm_links:
            root_causes.append("LLM Never Suggested")
            explanations.append(f"The LLM made zero traceability suggestions for '{code_name}'.")
            actions.append("Check whether a design element exists whose description semantically matches this function.")
        else:
            rejected = [l for l in llm_links if l.get("verification_status") == "REJECTED"]
            uncertain = [l for l in llm_links if l.get("verification_status") == "UNCERTAIN"]
            if rejected and not uncertain:
                root_causes.append("LLM Suggested but Rejected")
                explanations.append(
                    f"The LLM suggested links for '{code_name}' but all lacked deterministic evidence (score < threshold)."
                )
                actions.append("Add explicit traceability tags (REQ_REF in docstring or XML mapping) to provide deterministic evidence.")
            elif uncertain:
                root_causes.append("Below Confidence Threshold")
                explanations.append(
                    f"Links for '{code_name}' exist but are inconclusive — insufficient deterministic evidence to confirm."
                )
                actions.append("Strengthen the docstring annotation or add the function to the XML traceability map.")

    if not root_causes:
        root_causes.append("Completely Untraced")
        explanations.append(f"'{code_name}' has no design link, no annotation, and no LLM suggestion.")
        actions.append("Review whether this function should exist; if so, add design element + annotation.")

    severity = max((_GAP_SEVERITY.get(rc, "LOW") for rc in root_causes),
                   key=lambda s: {"HIGH": 2, "MEDIUM": 1, "LOW": 0}[s])

    return {
        "artifact_id":        code_name,
        "artifact_name":      code_name,
        "artifact_type":      "Code Element",
        "artifact_file":      code_file,
        "root_causes":        root_causes,
        "severity":           severity,
        "explanation":        " ".join(explanations),
        "recommended_action": " ".join(f"({i+1}) {a}" for i, a in enumerate(actions)),
    }


def _diagnose_requirement_gap(req: Dict, pipeline_data: Dict) -> Dict:
    """Specialist: classify why a requirement has no forward traceability chain."""
    req_id   = req.get("id", "")
    req_name = req.get("name", req_id)
    arch_blocks  = pipeline_data["architecture_blocks"]
    final_links  = pipeline_data["final_links"]
    req_to_arch  = pipeline_data["req_to_arch"]
    arch_to_design = pipeline_data["arch_to_design"]
    design_to_code = pipeline_data["design_to_code"]

    root_causes: list = []
    explanations: list = []
    actions: list = []

    # 1. No architecture allocation
    allocated = any(req_id in a.get("allocated_requirements", []) for a in arch_blocks)
    if not allocated and req_id not in req_to_arch:
        root_causes.append("Missing Architecture Allocation")
        explanations.append(
            f"Requirement '{req_id}' is not allocated to any architecture block."
        )
        actions.append(f"Allocate '{req_id}' to the appropriate architecture block in the SysML spec.")
    else:
        # 2. Partial chain — check where chain breaks
        arch_ids = req_to_arch.get(req_id, [])
        chain_ok = False
        for arch_id in arch_ids:
            design_ids = arch_to_design.get(arch_id, [])
            for did in design_ids:
                if did in design_to_code:
                    chain_ok = True
        if not chain_ok:
            root_causes.append("Partial Chain Broken")
            explanations.append(
                f"'{req_id}' has an architecture link but the chain breaks at "
                f"{'Design→Code' if arch_ids else 'Architecture→Design'} level."
            )
            actions.append("Ensure the design element and its code implementation are both present and linked.")

    # 3. LLM suggestion status
    if not root_causes:
        llm_links = [l for l in final_links if l.get("source_id") == req_id and not l.get("llm_missed", False)]
        if not llm_links:
            root_causes.append("LLM Never Suggested")
            explanations.append(f"LLM made no traceability suggestions for requirement '{req_id}'.")
            actions.append("Check requirement text clarity; the LLM may not have recognized a code match.")
        else:
            rejected = [l for l in llm_links if l.get("verification_status") == "REJECTED"]
            if rejected:
                root_causes.append("LLM Suggested but Rejected")
                explanations.append(f"LLM suggested links for '{req_id}' but none had sufficient deterministic evidence.")
                actions.append("Add explicit traceability evidence (docstrings, XML mapping) for the implementing code.")

    if not root_causes:
        root_causes.append("No Requirement Coverage")
        explanations.append(f"Requirement '{req_id}' has no allocation, no design link, and no code implementation.")
        actions.append("Review whether this requirement is implemented; if so, trace the full chain.")

    severity = max((_GAP_SEVERITY.get(rc, "LOW") for rc in root_causes),
                   key=lambda s: {"HIGH": 2, "MEDIUM": 1, "LOW": 0}[s])

    return {
        "artifact_id":        req_id,
        "artifact_name":      req_name,
        "artifact_type":      "Requirement",
        "artifact_file":      "",
        "root_causes":        root_causes,
        "severity":           severity,
        "explanation":        " ".join(explanations),
        "recommended_action": " ".join(f"({i+1}) {a}" for i, a in enumerate(actions)),
    }


def _diagnose_arch_gap(arch: Dict, pipeline_data: Dict) -> Dict:
    """Specialist: classify why an architecture block has no forward traceability chain."""
    arch_id   = arch.get("id", "")
    arch_name = arch.get("name", arch_id)
    final_links    = pipeline_data["final_links"]
    arch_to_design = pipeline_data["arch_to_design"]
    design_to_code = pipeline_data["design_to_code"]

    root_causes: list = []
    explanations: list = []
    actions: list = []

    # 1. No design refinement
    if arch_id not in arch_to_design:
        root_causes.append("No Design Refinement")
        explanations.append(
            f"Architecture block '{arch_name}' has no linked design elements."
        )
        actions.append(f"Add design elements (interfaces or interactions) that refine '{arch_name}' in the detailed design spec.")
    else:
        # 2. Design chain broken
        design_ids = arch_to_design.get(arch_id, [])
        any_code = any(did in design_to_code for did in design_ids)
        if not any_code:
            root_causes.append("Partial Chain Broken")
            explanations.append(
                f"'{arch_name}' has design elements but none of them link to code."
            )
            actions.append("Implement the design elements for this block and annotate the code with proper docstrings.")

    # 3. LLM suggestion status
    if not root_causes:
        llm_links = [
            l for l in final_links
            if l.get("source_id") == arch_id and not l.get("llm_missed", False)
        ]
        if not llm_links:
            root_causes.append("LLM Never Suggested")
            explanations.append(f"LLM made no Architecture→Design link suggestions for '{arch_name}'.")
            actions.append("Verify that design element names/descriptions reference this architecture block.")
        else:
            rejected = [l for l in llm_links if l.get("verification_status") == "REJECTED"]
            if rejected:
                root_causes.append("LLM Suggested but Rejected")
                explanations.append(f"LLM suggested Arch→Design links for '{arch_name}' but none had sufficient evidence.")
                actions.append("Ensure design element descriptions explicitly reference the architecture block name.")

    if not root_causes:
        root_causes.append("Completely Untraced")
        explanations.append(f"Architecture block '{arch_name}' has no design or code links.")
        actions.append("Review the design spec and ensure this block is fully refined.")

    severity = max((_GAP_SEVERITY.get(rc, "LOW") for rc in root_causes),
                   key=lambda s: {"HIGH": 2, "MEDIUM": 1, "LOW": 0}[s])

    return {
        "artifact_id":        arch_id,
        "artifact_name":      arch_name,
        "artifact_type":      "Architecture Block",
        "artifact_file":      "",
        "root_causes":        root_causes,
        "severity":           severity,
        "explanation":        " ".join(explanations),
        "recommended_action": " ".join(f"({i+1}) {a}" for i, a in enumerate(actions)),
    }


def _diagnose_design_gap(design_elem: Dict, pipeline_data: Dict) -> Dict:
    """Specialist: classify why a design element has no forward traceability to code."""
    design_id   = design_elem.get("id", "")
    design_name = design_elem.get("name", design_id)
    final_links    = pipeline_data["final_links"]
    design_to_code = pipeline_data["design_to_code"]
    code_elements  = pipeline_data["code_elements"]

    root_causes: list = []
    explanations: list = []
    actions: list = []

    # 1. No code implementation
    if design_id not in design_to_code:
        root_causes.append("No Code Implementation")
        explanations.append(
            f"Design element '{design_name}' has no linked code element."
        )
        # Check loose name match
        name_tokens = set(design_name.lower().replace("_", " ").split())
        loose_match = next(
            (c.get("name") for c in code_elements
             if any(tok in c.get("name", "").lower() for tok in name_tokens if len(tok) > 3)),
            None
        )
        if loose_match:
            actions.append(
                f"Candidate code element '{loose_match}' may implement this design element — "
                "add a docstring annotation and/or XML mapping to establish the link."
            )
        else:
            actions.append(f"Implement '{design_name}' in code and annotate with a matching docstring or XML mapping.")

    # 2. LLM suggestion status
    if not root_causes:
        llm_links = [
            l for l in final_links
            if l.get("source_id") == design_id and not l.get("llm_missed", False)
        ]
        if not llm_links:
            root_causes.append("LLM Never Suggested")
            explanations.append(f"LLM made no Design→Code suggestions for '{design_name}'.")
            actions.append("Verify that the implementing code element's name or docstring references this design element.")
        else:
            rejected = [l for l in llm_links if l.get("verification_status") == "REJECTED"]
            uncertain = [l for l in llm_links if l.get("verification_status") == "UNCERTAIN"]
            if rejected and not uncertain:
                root_causes.append("LLM Suggested but Rejected")
                explanations.append(f"LLM suggested Design→Code links for '{design_name}' but all lacked evidence.")
                actions.append("Add the design element name or ID to the implementing code's docstring.")
            elif uncertain:
                root_causes.append("Below Confidence Threshold")
                explanations.append(
                    f"Links for '{design_name}' are inconclusive — partial evidence found but below threshold."
                )
                actions.append("Strengthen the code docstring with more design-specific terminology.")

    if not root_causes:
        root_causes.append("Completely Untraced")
        explanations.append(f"Design element '{design_name}' has no code link and no LLM suggestion.")
        actions.append("Verify this element is implemented and add explicit traceability annotations.")

    severity = max((_GAP_SEVERITY.get(rc, "LOW") for rc in root_causes),
                   key=lambda s: {"HIGH": 2, "MEDIUM": 1, "LOW": 0}[s])

    return {
        "artifact_id":        design_id,
        "artifact_name":      design_name,
        "artifact_type":      "Design Element",
        "artifact_file":      "",
        "root_causes":        root_causes,
        "severity":           severity,
        "explanation":        " ".join(explanations),
        "recommended_action": " ".join(f"({i+1}) {a}" for i, a in enumerate(actions)),
    }


def _diagnose_open_gap(artifact: Dict, artifact_type: str, pipeline_data: Dict) -> Dict:
    """Dispatcher: route to the appropriate specialist based on artifact type."""
    _specialists = {
        "code":         _diagnose_code_gap,
        "requirement":  _diagnose_requirement_gap,
        "architecture": _diagnose_arch_gap,
        "design":       _diagnose_design_gap,
    }
    fn = _specialists.get(artifact_type, _diagnose_code_gap)
    return fn(artifact, pipeline_data)


def _build_gap_analysis_html(gap_diagnoses: List[Dict]) -> str:
    """Render the Open Gap Analysis section as an HTML block."""
    if not gap_diagnoses:
        return ""

    severity_order  = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    severity_color  = {"HIGH": "#e74c3c", "MEDIUM": "#f39c12", "LOW": "#3498db"}

    sorted_diags = sorted(gap_diagnoses,
                          key=lambda d: severity_order.get(d.get("severity", "LOW"), 2))

    # Build table rows
    row_parts = []
    td = "padding:10px; border-bottom:1px solid #ecf0f1; vertical-align:top;"
    for diag in sorted_diags:
        # Root-cause pills — plain style, no per-category color
        pills = "".join(
            "<span style='display:inline-block; padding:3px 8px; border-radius:4px; "
            "font-size:11px; font-weight:bold; background:#ecf0f1; color:#2c3e50; "
            "margin:2px;'>" + rc + "</span>"
            for rc in diag.get("root_causes", [])
        )
        sev       = diag.get("severity", "LOW")
        sev_color = severity_color.get(sev, "#7f8c8d")
        sev_pill  = (
            "<span style='padding:3px 8px; border-radius:4px; font-size:11px; "
            "font-weight:bold; background:" + sev_color + "; color:white;'>" + sev + "</span>"
        )
        art_name = diag.get("artifact_name", "")
        art_file = diag.get("artifact_file", "")
        art_type = diag.get("artifact_type", "")
        file_str = ("<br><small style='color:#888;'>" + art_file + "</small>") if art_file else ""
        row_parts.append(
            "<tr>"
            "<td style='" + td + "'><strong>" + art_name + "</strong>" + file_str + "</td>"
            "<td style='" + td + "'><span style='background:#ecf0f1; padding:3px 8px; "
            "border-radius:4px; font-size:11px;'>" + art_type + "</span></td>"
            "<td style='" + td + "'>" + pills + "</td>"
            "<td style='" + td + " text-align:center;'>" + sev_pill + "</td>"
            "<td style='" + td + " font-size:12px; color:#555;'>" + diag.get("explanation", "") + "</td>"
            "<td style='" + td + " font-size:12px;'>" + diag.get("recommended_action", "") + "</td>"
            "</tr>"
        )

    rows_html = "".join(row_parts)
    n = len(gap_diagnoses)

    return (
        "<div class='section' style='border-left:4px solid #e74c3c; padding:0;'>"
        "<details>"
        "<summary style='cursor:pointer; padding:18px 20px; list-style:none; display:flex; "
        "align-items:center; justify-content:space-between; border-radius:8px;'>"
        "<h2 style='color:#e74c3c; margin:0; font-size:1.2em;'>Open Gap Analysis (" + str(n) + ")</h2>"
        "<span class='section-toggle' style='font-size:12px; color:#888; white-space:nowrap; margin-left:12px;'>Click to expand &#9660;</span>"
        "</summary>"
        "<div style='padding:0 20px 20px 20px;'>"
        "<table style='width:100%; border-collapse:collapse;'>"
        "<thead><tr style='background:#34495e; color:white;'>"
        "<th style='padding:12px; text-align:left; width:15%;'>Artifact</th>"
        "<th style='padding:12px; text-align:left; width:12%;'>Layer</th>"
        "<th style='padding:12px; text-align:left; width:20%;'>Root Cause(s)</th>"
        "<th style='padding:12px; text-align:center; width:8%;'>Severity</th>"
        "<th style='padding:12px; text-align:left; width:23%;'>Explanation</th>"
        "<th style='padding:12px; text-align:left; width:22%;'>Recommended Action</th>"
        "</tr></thead>"
        "<tbody>" + rows_html + "</tbody>"
        "</table>"
        "</div>"
        "</details>"
        "</div>"
    )


# ============================================================================
# Deterministic Verification — Architecture → Design
# ============================================================================

def _deterministic_verify_arch_to_design_link(
    link: Dict[str, Any],
    architecture_blocks: List[Dict],
    design_elements: List[Dict]
) -> Dict[str, Any]:
    """
    Cross-check an LLM-generated Architecture→Design link using deterministic evidence.

    Evidence sources (mirroring _deterministic_verify_link structure):
    - Shared requirement IDs between arch block and design element
    - Name similarity (arch block name tokens appear in design element name)
    - Design element explicitly lists arch block in its metadata
    - Description keyword overlap
    - LLM confidence as supporting evidence
    """
    evidence = []
    verification_score = 0

    source_id = link.get("source_id", "")
    target_id = link.get("target_id", "")
    llm_confidence = link.get("llm_confidence", 0)

    arch = next((a for a in architecture_blocks if a.get("id") == source_id), None)
    design = next((d for d in design_elements if d.get("id") == target_id), None)

    if not arch or not design:
        return {"status": "REJECTED", "evidence": ["[X] Arch block or design element not found"], "verification_score": 0, "confidence_modifier": 0}

    arch_name_lower = arch.get("name", "").lower()
    arch_desc_lower = str(arch.get("description", "")).lower()
    arch_reqs = set(arch.get("allocated_requirements", []))

    design_name_lower = design.get("name", "").lower()
    design_desc_lower = str(design.get("description", "")).lower()
    design_reqs = design.get("requirements", [])
    if isinstance(design_reqs, str):
        design_reqs = [r.strip() for r in design_reqs.split(",")]
    design_reqs = set(design_reqs)

    # =========================================================================
    # CHECK 1: Shared requirement IDs (strongest signal) — 40 points
    # Both arch block and design element are allocated to same requirement(s)
    # =========================================================================
    shared_reqs = arch_reqs & design_reqs
    if len(shared_reqs) >= 2:
        evidence.append(f"[OK] Shared requirements (strong): {', '.join(sorted(shared_reqs)[:3])}")
        verification_score += 40
    elif len(shared_reqs) == 1:
        evidence.append(f"[OK] Shared requirement: {', '.join(shared_reqs)}")
        verification_score += 25

    # =========================================================================
    # CHECK 2: Name similarity — arch name tokens appear in design name (30 pts)
    # =========================================================================
    arch_name_tokens = set(re.findall(r'\b\w{3,}\b', arch_name_lower))
    design_name_tokens = set(re.findall(r'\b\w{3,}\b', design_name_lower))
    common_name_tokens = arch_name_tokens & design_name_tokens
    if len(common_name_tokens) >= 2:
        evidence.append(f"[OK] Strong name overlap: {', '.join(sorted(common_name_tokens)[:3])}")
        verification_score += 30
    elif len(common_name_tokens) == 1:
        evidence.append(f"[-] Partial name overlap: {', '.join(common_name_tokens)}")
        verification_score += 15
    elif arch_name_lower in design_name_lower or design_name_lower in arch_name_lower:
        evidence.append(f"[OK] Name substring match: {arch.get('name','')} ↔ {design.get('name','')}")
        verification_score += 25

    # =========================================================================
    # CHECK 3: Design element explicitly references arch block name (20 pts)
    # =========================================================================
    if arch_name_lower in design_desc_lower:
        evidence.append(f"[OK] Arch block name appears in design description")
        verification_score += 20

    # =========================================================================
    # CHECK 4: Description keyword overlap (15 pts)
    # =========================================================================
    arch_kw = set(re.findall(r'\b\w{5,}\b', arch_desc_lower))
    design_kw = set(re.findall(r'\b\w{5,}\b', design_desc_lower))
    stop = {'which', 'their', 'these', 'those', 'where', 'there', 'shall', 'should', 'system', 'element', 'block'}
    arch_kw -= stop
    design_kw -= stop
    common_kw = arch_kw & design_kw
    if len(common_kw) >= 3:
        evidence.append(f"[OK] Description keyword overlap: {', '.join(sorted(common_kw)[:4])}")
        verification_score += 15

    # =========================================================================
    # CHECK 5: LLM confidence as supporting evidence
    # =========================================================================
    if llm_confidence >= 0.90:
        evidence.append(f"[OK] Very high LLM confidence ({llm_confidence:.0%})")
        verification_score += 25
    elif llm_confidence >= 0.80:
        evidence.append(f"[OK] High LLM confidence ({llm_confidence:.0%})")
        verification_score += 15
    elif llm_confidence >= 0.70:
        evidence.append(f"[-] Good LLM confidence ({llm_confidence:.0%})")
        verification_score += 8

    # Determine status
    if verification_score >= 40:
        status = "CONFIRMED"
    elif verification_score >= 20:
        status = "UNCERTAIN"
    else:
        status = "REJECTED"

    if not evidence:
        evidence.append("[X] No deterministic evidence found")

    return {
        "status": status,
        "evidence": evidence,
        "verification_score": verification_score,
        "confidence_modifier": verification_score / 100.0
    }


# ============================================================================
# Deterministic Verification — Design → Code
# ============================================================================

def _deterministic_verify_design_to_code_link(
    link: Dict[str, Any],
    design_elements: List[Dict],
    code_elements: List[Dict]
) -> Dict[str, Any]:
    """
    Cross-check an LLM-generated Design→Code link using deterministic evidence.

    Evidence sources:
    - Exact or near-exact name match between design element and code element
    - Code docstring mentions design element name
    - Operation/keyword overlap between design description and code docstring
    - Code file path contains design element name
    - LLM confidence as supporting evidence
    """
    evidence = []
    verification_score = 0

    source_id = link.get("source_id", "")
    target_name = link.get("target_name", "")
    llm_confidence = link.get("llm_confidence", 0)

    design = next((d for d in design_elements if d.get("id") == source_id), None)
    code_elem = next((c for c in code_elements if c.get("name", "").lower() == target_name.lower()), None)

    if not design or not code_elem:
        # Still try partial evidence with whatever we have
        pass

    design_name = design.get("name", "") if design else source_id
    design_name_lower = design_name.lower()
    design_desc_lower = str(design.get("description", "")).lower() if design else ""
    design_type = design.get("type", "").lower() if design else ""

    code_name_lower = target_name.lower()
    code_docstring = code_elem.get("docstring", "").lower() if code_elem else ""
    code_file = code_elem.get("file", "").lower() if code_elem else ""
    code_type = code_elem.get("type", "").lower() if code_elem else ""

    # =========================================================================
    # CHECK 1: Exact name match (strongest signal) — 40 points
    # =========================================================================
    if design_name_lower == code_name_lower:
        evidence.append(f"[OK] Exact name match: {design_name} ↔ {target_name}")
        verification_score += 40
    else:
        # Near-match: one is contained within the other, or share key tokens
        design_tokens = set(re.findall(r'\b\w{3,}\b', design_name_lower))
        code_tokens = set(re.findall(r'\b\w{3,}\b', code_name_lower))
        common = design_tokens & code_tokens
        if len(common) >= 2:
            evidence.append(f"[OK] Strong name token overlap: {', '.join(sorted(common)[:3])}")
            verification_score += 25
        elif design_name_lower in code_name_lower or code_name_lower in design_name_lower:
            evidence.append(f"[-] Name substring: {design_name} ↔ {target_name}")
            verification_score += 15
        elif len(common) == 1:
            evidence.append(f"[-] Partial name token: {', '.join(common)}")
            verification_score += 8

    # =========================================================================
    # CHECK 2: Design element name appears in code docstring (25 points)
    # =========================================================================
    if design_name_lower in code_docstring:
        evidence.append(f"[OK] Design element name in code docstring")
        verification_score += 25
    elif source_id.lower() in code_docstring:
        evidence.append(f"[OK] Design element ID mentioned in docstring")
        verification_score += 20

    # =========================================================================
    # CHECK 3: Operation/keyword overlap — design description vs code docstring (20 pts)
    # =========================================================================
    if design_desc_lower and code_docstring:
        design_kw = set(re.findall(r'\b\w{5,}\b', design_desc_lower))
        code_kw = set(re.findall(r'\b\w{5,}\b', code_docstring))
        stop = {'which', 'their', 'these', 'those', 'where', 'there', 'shall', 'should', 'class', 'function', 'method', 'return', 'param'}
        design_kw -= stop
        code_kw -= stop
        common_kw = design_kw & code_kw
        if len(common_kw) >= 3:
            evidence.append(f"[OK] Strong description/docstring overlap: {', '.join(sorted(common_kw)[:4])}")
            verification_score += 20
        elif len(common_kw) >= 2:
            evidence.append(f"[-] Moderate description/docstring overlap: {', '.join(sorted(common_kw)[:3])}")
            verification_score += 10

    # =========================================================================
    # CHECK 4: Code file path contains design element name (10 points)
    # =========================================================================
    design_file_hint = re.sub(r'[^a-z0-9]', '', design_name_lower)
    code_file_clean = re.sub(r'[^a-z0-9/]', '', code_file)
    if design_file_hint and len(design_file_hint) >= 4 and design_file_hint in code_file_clean:
        evidence.append(f"[OK] Design name found in code file path: {code_elem.get('file', '') if code_elem else ''}")
        verification_score += 10

    # =========================================================================
    # CHECK 5: Type consistency (10 points)
    # state_machine/component → class; interface → class; operation/sequence → function
    # =========================================================================
    type_match = False
    if design_type in ("state_machine", "component", "data_type") and code_type == "class":
        type_match = True
    elif design_type in ("sequence", "conditional", "interaction", "operation") and code_type == "function":
        type_match = True
    elif design_type == "interface" and code_type in ("class", "function"):
        type_match = True
    if type_match:
        evidence.append(f"[OK] Type consistency: design {design_type} ↔ code {code_type}")
        verification_score += 10

    # =========================================================================
    # CHECK 6: LLM confidence as supporting evidence
    # =========================================================================
    if llm_confidence >= 0.90:
        evidence.append(f"[OK] Very high LLM confidence ({llm_confidence:.0%})")
        verification_score += 25
    elif llm_confidence >= 0.80:
        evidence.append(f"[OK] High LLM confidence ({llm_confidence:.0%})")
        verification_score += 15
    elif llm_confidence >= 0.70:
        evidence.append(f"[-] Good LLM confidence ({llm_confidence:.0%})")
        verification_score += 8

    # Determine status
    if verification_score >= 40:
        status = "CONFIRMED"
    elif verification_score >= 20:
        status = "UNCERTAIN"
    else:
        status = "REJECTED"

    if not evidence:
        evidence.append("[X] No deterministic evidence found")

    return {
        "status": status,
        "evidence": evidence,
        "verification_score": verification_score,
        "confidence_modifier": verification_score / 100.0
    }


# ============================================================================
# Deterministic Baseline (for comparison)
# ============================================================================

def _build_deterministic_baseline(
    requirements: List[Dict],
    design_elements: List[Dict],
    code_elements: List[Dict],
    traceability_map: List[Dict]
) -> List[Dict]:
    """Build pure deterministic traceability baseline (no LLM)."""
    links = []
    
    # Method 1: XML traceability mappings
    for trace in traceability_map:
        req_id = trace.get("requirement_id", "")
        component = trace.get("component", "")
        
        req = next((r for r in requirements if r.get("id") == req_id), None)
        if req:
            links.append({
                "source_type": "requirement",
                "source_id": req_id,
                "source_name": req.get("name", ""),
                "target_type": "component",
                "target_id": component,
                "target_name": component,
                "link_type": "requirement_to_design",
                "final_confidence": 1.0,
                "method": "xml_mapping"
            })
    
    # Method 2: Docstring requirement tags
    req_pattern = r'Satisfies requirements:\s*\[([^\]]+)\]'
    
    for code_elem in code_elements:
        docstring = code_elem.get("docstring", "")
        matches = re.findall(req_pattern, docstring, re.IGNORECASE)
        
        for match in matches:
            req_ids = [r.strip() for r in match.split(",")]
            for req_id in req_ids:
                req = next((r for r in requirements if r.get("id") == req_id), None)
                if req:
                    links.append({
                        "source_type": "requirement",
                        "source_id": req_id,
                        "source_name": req.get("name", ""),
                        "target_type": code_elem.get("type", ""),
                        "target_id": code_elem.get("name", ""),
                        "target_name": code_elem.get("name", ""),
                        "link_type": "requirement_to_code",
                        "final_confidence": 1.0,
                        "method": "docstring_tag"
                    })
    
    # Method 3: Design spec requirement references
    for design_elem in design_elements:
        elem_reqs = design_elem.get("requirements", [])
        if isinstance(elem_reqs, list):
            for req_id in elem_reqs:
                req = next((r for r in requirements if r.get("id") == req_id), None)
                if req:
                    links.append({
                        "source_type": "requirement",
                        "source_id": req_id,
                        "source_name": req.get("name", ""),
                        "target_type": design_elem.get("type", "component"),
                        "target_id": design_elem.get("id", ""),
                        "target_name": design_elem.get("name", ""),
                        "link_type": "requirement_to_design",
                        "final_confidence": 1.0,
                        "method": "design_spec"
                    })
    
    return links


# ============================================================================
# Rectification and Merging
# ============================================================================

def _rectify_traceability_matrix(
    llm_links: List[Dict],
    verified_links: List[Dict],
    deterministic_links: List[Dict]
) -> Dict[str, Any]:
    """
    Merge LLM and deterministic results with cross-verification.

    CROSS-VERIFICATION LOGIC:
    - UNCERTAIN LLM links that also appear in deterministic baseline → CONFIRMED
    - REJECTED LLM links that also appear in deterministic baseline → CONFIRMED
    - This provides corroborating evidence from both approaches
    """
    final_links = []
    confirmed = []
    uncertain = []
    rejected = []

    # Build deterministic link lookup for cross-verification
    det_link_keys = {(l.get("source_id"), l.get("target_name")): l for l in deterministic_links}

    # Process each verified LLM link
    for link in verified_links:
        status = link.get("verification_status", "")
        key = (link.get("source_id"), link.get("target_name"))

        if status == "CONFIRMED":
            # Already confirmed - add to final
            confirmed.append(link)
            final_links.append(link)

        elif status == "UNCERTAIN":
            # Cross-verify with deterministic baseline
            if key in det_link_keys:
                # Found in deterministic baseline - upgrade to CONFIRMED
                link["verification_status"] = "CONFIRMED"
                link["deterministic_evidence"] = link.get("deterministic_evidence", []) + [
                    "[OK] Cross-verified: Also found by deterministic baseline"
                ]
                link["verification_score"] = link.get("verification_score", 0) + 30
                link["final_confidence"] = min(1.0, link.get("final_confidence", 0.5) + 0.2)
                confirmed.append(link)
                final_links.append(link)
            elif link.get("llm_confidence", 0) >= 0.85:
                # High LLM confidence - auto-accept without human review
                link["verification_status"] = "CONFIRMED"
                link["deterministic_evidence"] = link.get("deterministic_evidence", []) + [
                    "[OK] Auto-accepted: High LLM confidence (≥0.85) semantic match"
                ]
                link["final_confidence"] = link.get("llm_confidence", 0.85)
                confirmed.append(link)
                final_links.append(link)
            else:
                # Lower confidence uncertain - auto-reject to avoid noise
                link["verification_status"] = "REJECTED"
                link["deterministic_evidence"] = link.get("deterministic_evidence", []) + [
                    "[-] Auto-rejected: Insufficient confidence for automated acceptance"
                ]
                rejected.append(link)

        elif status == "REJECTED":
            # Cross-verify rejected links too - deterministic might have found them
            if key in det_link_keys:
                # Deterministic found it - upgrade to CONFIRMED (LLM was right!)
                link["verification_status"] = "CONFIRMED"
                link["deterministic_evidence"] = link.get("deterministic_evidence", []) + [
                    "[OK] Rescued: Deterministic baseline confirms this link"
                ]
                link["verification_score"] = link.get("verification_score", 0) + 40
                link["final_confidence"] = min(1.0, link.get("final_confidence", 0.3) + 0.3)
                confirmed.append(link)
                final_links.append(link)
            else:
                # Truly rejected - no evidence from either approach
                rejected.append(link)

    # Add deterministic-only links (LLM missed these)
    llm_link_keys = {(l.get("source_id"), l.get("target_name")) for l in llm_links}
    for det_link in deterministic_links:
        key = (det_link.get("source_id"), det_link.get("target_name"))
        if key not in llm_link_keys:
            det_link["verification_status"] = "DETERMINISTIC_ONLY"
            det_link["final_confidence"] = 1.0
            det_link["llm_missed"] = True
            det_link["deterministic_evidence"] = ["[OK] Found by deterministic baseline"]
            final_links.append(det_link)

    return {
        "final_links": final_links,
        "confirmed_links": confirmed,
        "uncertain_links": uncertain,
        "rejected_links": rejected,
        "deterministic_only": [l for l in final_links if l.get("llm_missed")]
    }


# ============================================================================
# MCP Tools
# ============================================================================

def _discover_latest_test_run(repo_root: str) -> Optional[str]:
    """Find the most recently modified results.md under tests/run_*/."""
    tests_dir = Path(repo_root) / "tests"
    if not tests_dir.is_dir():
        return None
    candidates = sorted(
        [d / "results.md" for d in tests_dir.glob("run_*") if (d / "results.md").exists()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return str(candidates[0]) if candidates else None


def _parse_results_md(md_path: str) -> tuple:
    """
    Parse a results.md file produced by tester.py.

    Returns (results, run_session, run_timestamp) where results is a list of
    {requirement_id, test_name, status, notes}.
    """
    results: List[Dict[str, Any]] = []
    run_session = ""
    run_timestamp = ""
    current_req: Optional[str] = None

    try:
        with open(md_path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip()
                if line.startswith("**Run Session:**"):
                    # **Run Session:** `run_20260311_194721`
                    m = re.search(r"`([^`]+)`", line)
                    if m:
                        run_session = m.group(1)
                elif line.startswith("**Timestamp:**"):
                    m = re.search(r"`([^`]+)`", line)
                    if m:
                        run_timestamp = m.group(1)
                elif line.startswith("### Requirement:"):
                    current_req = line.replace("### Requirement:", "").strip()
                elif line.startswith("| test_") and current_req:
                    parts = [p.strip() for p in line.split("|")]
                    # | test_name | status | notes |  →  parts[1], parts[2], parts[3]
                    if len(parts) >= 4:
                        results.append({
                            "requirement_id": current_req,
                            "test_name": parts[1],
                            "status": parts[2],
                            "notes": parts[3].strip("`"),
                        })
    except Exception as e:
        print(f"   [WARNING] Could not parse {md_path}: {e}", flush=True, file=sys.stderr)

    return results, run_session, run_timestamp


@mcp.tool()
def parse_all_traceability_inputs(
    xml_path: str,
    design_json_path: str,
    code_dir: str,
    db_path: str = "traceability_llm.db"
) -> Dict[str, Any]:
    """
    Parse all input files for traceability analysis and store in SQLite database.

    Args:
        xml_path: Path to SysML requirements XML
        design_json_path: Path to design specification JSON
        code_dir: Directory containing Python code
        db_path: Path to SQLite database for storing parsed data

    Returns:
        Dict with 'db_path' and summary of parsed counts
    """
    print(f"\n[PARSE] Parsing traceability inputs...", flush=True, file=sys.stderr)

    try:
        # Normalize db_path
        db_path = _normalize_path(db_path)

        # Ensure output directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        # Parse requirements, traceability map, and architecture blocks from XML
        requirements, traceability_map, architecture_blocks = _parse_sysml_xml(xml_path)
        print(f"   [OK] Parsed {len(requirements)} requirements from XML", flush=True, file=sys.stderr)
        print(f"   [OK] Found {len(traceability_map)} XML traceability mappings", flush=True, file=sys.stderr)
        print(f"   [OK] Parsed {len(architecture_blocks)} architecture blocks from XML", flush=True, file=sys.stderr)

        # Parse design specification
        design_elements = _parse_design_json(design_json_path)
        print(f"   [OK] Parsed {len(design_elements)} design elements from JSON", flush=True, file=sys.stderr)

        # Parse code — pass design_elements so infrastructure types can be skipped at parse time
        code_elements = _parse_python_code(code_dir, design_elements=design_elements)
        print(f"   [OK] Parsed {len(code_elements)} traceable code elements from Python files", flush=True, file=sys.stderr)

        # Auto-discover and parse unit test results
        repo_root = str(Path(code_dir).parent.parent)  # uc3_a2a_pipeline/out → repo root
        results_md_path = _discover_latest_test_run(repo_root)
        test_results: List[Dict] = []
        run_session = ""
        run_timestamp = ""
        if results_md_path:
            test_results, run_session, run_timestamp = _parse_results_md(results_md_path)
            print(f"   [OK] Parsed {len(test_results)} test results from {Path(results_md_path).parent.name}/results.md", flush=True, file=sys.stderr)
        else:
            print(f"   [INFO] No test results found under {repo_root}/tests/ — skipping test evidence", flush=True, file=sys.stderr)

        # Store all parsed data in SQLite database
        print(f"\n   [DB] Storing parsed data in SQLite: {db_path}", flush=True, file=sys.stderr)
        db = TraceabilityDatabaseLLM(db_path)
        db.store_requirements(requirements)
        db.store_architecture_blocks(architecture_blocks)
        db.store_design_elements(design_elements)
        db.store_code_elements(code_elements)
        db.store_traceability_map(traceability_map)
        if test_results:
            db.store_test_results(test_results, run_session=run_session, run_timestamp=run_timestamp)
        db.close()

        print(f"   [OK] Stored all parsed data in database", flush=True, file=sys.stderr)

        return _ensure_dict_return({
            "db_path": db_path,
            "summary": {
                "requirements_count": len(requirements),
                "architecture_blocks_count": len(architecture_blocks),
                "design_elements_count": len(design_elements),
                "code_elements_count": len(code_elements),
                "traceability_map_count": len(traceability_map),
                "test_results_count": len(test_results),
                "test_run_session": run_session,
            },
            "user_message": f"Parsed data stored in database: {db_path}"
        }, "parse_all_traceability_inputs")

    except Exception as e:
        error_msg = f"Failed to parse inputs: {str(e)}"
        print(f"   [ERROR] {error_msg}", flush=True, file=sys.stderr)
        import traceback
        traceback.print_exc()
        return _ensure_dict_return({"error": error_msg}, "parse_all_traceability_inputs")


@mcp.tool()
def build_llm_verified_traceability_matrix(
    db_path: str = "traceability_llm.db",
    llm_model: str = "gpt-4o"
) -> Dict[str, Any]:
    """
    Build traceability matrix using LLM semantic analysis with deterministic verification.

    HYBRID APPROACH:
    1. LLM generates candidate links (semantic understanding)
    2. Deterministic algorithms verify each link (evidence-based)
    3. Merge results with confidence scores
    4. Separate confirmed/uncertain/rejected for human review

    Args:
        db_path: Path to SQLite database containing parsed data from parse_all_traceability_inputs
        llm_model: OpenAI model to use (default: gpt-4o)

    Returns:
        Dict with 'db_path' - all results stored in database
    """
    print(f"\n[HYBRID] LLM + Deterministic Traceability Analysis", flush=True, file=sys.stderr)

    try:
        # Load input data from SQLite database
        db_path = _normalize_path(db_path)
        print(f"   [LOAD] Reading parsed data from database: {db_path}", flush=True, file=sys.stderr)
        db = TraceabilityDatabaseLLM(db_path)

        requirements = db.get_requirements()
        architecture_blocks = db.get_architecture_blocks()
        design_elements = db.get_design_elements()
        code_elements = db.get_code_elements()
        traceability_map = db.get_traceability_map()

        print(f"   [OK] Loaded {len(requirements)} requirements", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(architecture_blocks)} architecture blocks", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(design_elements)} design elements", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(code_elements)} code elements", flush=True, file=sys.stderr)
        
        if not requirements:
            return _ensure_dict_return({"error": "No requirements found"}, "build_llm_verified_traceability_matrix")
        
        # PHASE 1: LLM Semantic Analysis for ALL V-Model layers
        print(f"   [1/6] Running LLM requirement→code analysis...", flush=True, file=sys.stderr)
        llm_links = []
        llm_arch_design_links = []
        llm_design_code_links = []
        llm_failed = False

        # 1a. Requirement → Code (existing)
        try:
            llm_links = _llm_generate_semantic_links(
                requirements,
                design_elements,
                code_elements,
                model=llm_model
            )
        except Exception as llm_error:
            llm_failed = True
            print(f"   [WARNING] LLM req→code analysis failed: {llm_error}", flush=True, file=sys.stderr)

        # 1b. Architecture → Design
        print(f"   [2/6] Running LLM architecture→design analysis...", flush=True, file=sys.stderr)
        try:
            llm_arch_design_links = _llm_generate_arch_to_design_links(
                architecture_blocks,
                design_elements,
                model=llm_model
            )
        except Exception as llm_error:
            print(f"   [WARNING] LLM arch→design analysis failed: {llm_error}", flush=True, file=sys.stderr)

        # Deterministic cross-check for arch→design links
        print(f"   [DET] Cross-checking {len(llm_arch_design_links)} arch→design links...", flush=True, file=sys.stderr)
        for link in llm_arch_design_links:
            verification = _deterministic_verify_arch_to_design_link(link, architecture_blocks, design_elements)
            link["verification_status"] = verification["status"]
            link["deterministic_evidence"] = verification["evidence"]
            link["verification_score"] = verification["verification_score"]
            link["final_confidence"] = _calculate_final_confidence(
                link.get("llm_confidence", 0.5),
                verification["status"],
                verification["verification_score"]
            )

        # 1c. Design → Code
        print(f"   [3/6] Running LLM design→code analysis...", flush=True, file=sys.stderr)
        try:
            llm_design_code_links = _llm_generate_design_to_code_links(
                design_elements,
                code_elements,
                model=llm_model
            )
        except Exception as llm_error:
            print(f"   [WARNING] LLM design→code analysis failed: {llm_error}", flush=True, file=sys.stderr)

        # Deterministic cross-check for design→code links
        print(f"   [DET] Cross-checking {len(llm_design_code_links)} design→code links...", flush=True, file=sys.stderr)
        for link in llm_design_code_links:
            verification = _deterministic_verify_design_to_code_link(link, design_elements, code_elements)
            link["verification_status"] = verification["status"]
            link["deterministic_evidence"] = verification["evidence"]
            link["verification_score"] = verification["verification_score"]
            link["final_confidence"] = _calculate_final_confidence(
                link.get("llm_confidence", 0.5),
                verification["status"],
                verification["verification_score"]
            )

        # Combine all V-model links (now all have verification_status)
        all_llm_vmodel_links = llm_arch_design_links + llm_design_code_links
        print(f"   [OK] Total V-model links: {len(all_llm_vmodel_links)} (arch→design: {len(llm_arch_design_links)}, design→code: {len(llm_design_code_links)})", flush=True, file=sys.stderr)

        # PHASE 2: Deterministic Verification (for requirement→code links)
        print(f"   [4/6] Verifying {len(llm_links)} requirement→code LLM suggestions...", flush=True, file=sys.stderr)
        verified_links = []
        
        for link in llm_links:
            verification = _deterministic_verify_link(
                link,
                requirements,
                design_elements,
                code_elements,
                traceability_map
            )
            
            link["verification_status"] = verification["status"]
            link["deterministic_evidence"] = verification["evidence"]
            link["verification_score"] = verification["verification_score"]
            link["final_confidence"] = _calculate_final_confidence(
                link.get("llm_confidence", 0.5),
                verification["status"],
                verification["verification_score"]
            )
            verified_links.append(link)
        
        # PHASE 3: Pure Deterministic Analysis (find what LLM missed)
        print(f"   [5/6] Running deterministic baseline...", flush=True, file=sys.stderr)
        deterministic_links = _build_deterministic_baseline(
            requirements,
            design_elements,
            code_elements,
            traceability_map
        )

        # PHASE 4: Rectify and Merge
        print(f"   [6/6] Rectifying and merging results...", flush=True, file=sys.stderr)
        rectified = _rectify_traceability_matrix(
            llm_links,
            verified_links,
            deterministic_links
        )
        
        # Calculate statistics
        confirmed_count = len(rectified["confirmed_links"])
        uncertain_count = len(rectified["uncertain_links"])
        rejected_count = len(rectified["rejected_links"])
        det_only_count = len(rectified["deterministic_only"])
        
        hallucination_rate = (rejected_count / max(len(llm_links), 1)) * 100
        precision = confirmed_count / max(len(llm_links), 1) if llm_links else 0
        recall = confirmed_count / max(confirmed_count + det_only_count, 1)
        f1_score = 2 * (precision * recall) / max(precision + recall, 0.001) if (precision + recall) > 0 else 0
        
        # Clear old links and store new ones in database
        db.clear_traceability_links()

        # Store requirement→code links
        for link in rectified["final_links"]:
            db.store_traceability_link(link)

        # Store V-model LLM links (arch→design, design→code)
        for link in all_llm_vmodel_links:
            db.store_traceability_link(link)

        # PHASE 4.5: LLM Code ↔ Test links (direct, without requirements as intermediate)
        print(f"   [4.5/6] Running LLM code↔test analysis...", flush=True, file=sys.stderr)
        unit_test_results_for_llm = db.get_test_results()
        code_test_links = []
        if unit_test_results_for_llm:
            try:
                code_test_links = _llm_generate_code_to_test_links(
                    code_elements,
                    unit_test_results_for_llm,
                    model=llm_model
                )
                if code_test_links:
                    db.store_code_test_links(code_test_links)
            except Exception as ct_err:
                print(f"   [WARNING] LLM code↔test analysis failed: {ct_err}", flush=True, file=sys.stderr)
        else:
            print(f"   [INFO] No unit test results in DB — skipping code↔test LLM analysis", flush=True, file=sys.stderr)

        # Store analysis session statistics
        total_llm_all = len(llm_links) + len(llm_arch_design_links) + len(llm_design_code_links)
        session_id = db.store_analysis_session({
            "total_llm_suggestions": total_llm_all,
            "confirmed_count": confirmed_count,
            "uncertain_count": uncertain_count,
            "rejected_count": rejected_count,
            "deterministic_only_count": det_only_count,
            "hallucination_rate": hallucination_rate,
            "precision": precision,
            "recall": recall,
            "f1_score": f1_score
        })
        db.close()

        print(f"\n   Results:", flush=True, file=sys.stderr)
        print(f"      [OK] Requirement→Code: {confirmed_count} confirmed, {uncertain_count} uncertain, {rejected_count} rejected", flush=True, file=sys.stderr)
        print(f"      [OK] Architecture→Design: {len(llm_arch_design_links)} LLM links", flush=True, file=sys.stderr)
        print(f"      [OK] Design→Code: {len(llm_design_code_links)} LLM links", flush=True, file=sys.stderr)
        print(f"      + Deterministic-only: {det_only_count} links (LLM missed)", flush=True, file=sys.stderr)
        print(f"      [OK] Unit Tests: {len(unit_test_results_for_llm)} parsed ({len([t for t in unit_test_results_for_llm if t['status'] == 'Passed'])} passed, {len([t for t in unit_test_results_for_llm if t['status'] != 'Passed'])} failed)", flush=True, file=sys.stderr)
        print(f"      [OK] Results stored in database: {db_path}", flush=True, file=sys.stderr)

        # Return only db_path to avoid large data passing through agent framework
        total_vmodel_links = len(rectified["final_links"]) + len(all_llm_vmodel_links)
        return _ensure_dict_return({
            "db_path": db_path,
            "session_id": session_id,
            "statistics": {
                "confirmed_count": confirmed_count,
                "uncertain_count": uncertain_count,
                "rejected_count": rejected_count,
                "deterministic_only_count": det_only_count,
                "arch_to_design_links": len(llm_arch_design_links),
                "design_to_code_links": len(llm_design_code_links),
                "total_final_links": total_vmodel_links,
                "hallucination_rate": round(hallucination_rate, 2),
                "precision": round(precision, 3),
                "recall": round(recall, 3),
                "f1_score": round(f1_score, 3)
            },
            "user_message": f"V-model traceability matrix built with {total_vmodel_links} total links. Stored in: {db_path}"
        }, "build_llm_verified_traceability_matrix")
        
    except Exception as e:
        error_msg = f"LLM verification failed: {str(e)}"
        print(f"   [ERROR] {error_msg}", flush=True, file=sys.stderr)
        import traceback
        traceback.print_exc()
        return _ensure_dict_return({"error": error_msg}, "build_llm_verified_traceability_matrix")


@mcp.tool()
def generate_verification_html_report(
    db_path: str,
    output_path: str
) -> Dict[str, Any]:
    """
    Generate comprehensive HTML verification report showing:
    1. LLM vs Deterministic comparison
    2. Verification evidence for each link
    3. Rectified final traceability matrix

    Args:
        db_path: Path to SQLite database containing traceability data
        output_path: Path to save comparison HTML report

    Returns:
        Report generation status with file paths
    """
    print(f"\n[REPORT] Generating Comparison HTML Report...", flush=True, file=sys.stderr)

    try:
        # Load all data from database
        db_path = _normalize_path(db_path)
        print(f"   [LOAD] Reading data from database: {db_path}", flush=True, file=sys.stderr)
        db = TraceabilityDatabaseLLM(db_path)

        all_links = db.get_traceability_links()
        # Unlinked code elements: not the target of any design→code link
        db.cursor.execute("SELECT name FROM code_elements WHERE excluded=0")
        _all_code_names = {r[0] for r in db.cursor.fetchall()}
        _all_test_results = db.get_test_results()
        _all_code_test_links = db.get_code_test_links()
        db.close()
        _linked_code_names = {l.get("target_name") for l in all_links if l.get("link_type") == "design_to_code"}
        unlinked_code_names = sorted(_all_code_names - _linked_code_names)

        # Helper: categorize a list of links by verification status
        def _cat(links):
            confirmed  = [l for l in links if l.get("verification_status") == "CONFIRMED"]
            uncertain  = [l for l in links if l.get("verification_status") == "UNCERTAIN"]
            rejected   = [l for l in links if l.get("verification_status") == "REJECTED"]
            det_only   = [l for l in links if l.get("verification_status") == "DETERMINISTIC_ONLY" or l.get("llm_missed", False)]
            return confirmed, uncertain, rejected, det_only

        # Split by V-model layer
        req_code_links    = [l for l in all_links if l.get("link_type") not in ("architecture_to_design", "design_to_code")]
        arch_design_links = [l for l in all_links if l.get("link_type") == "architecture_to_design"]
        design_code_links = [l for l in all_links if l.get("link_type") == "design_to_code"]

        rc_confirmed, rc_uncertain, rc_rejected, rc_det_only = _cat(req_code_links)
        ad_confirmed, ad_uncertain, ad_rejected, ad_det_only = _cat(arch_design_links)
        dc_confirmed, dc_uncertain, dc_rejected, dc_det_only = _cat(design_code_links)

        # Cross-layer totals (confirmed = LLM + deterministic agree; rejected = unconfirmed)
        total_confirmed     = len(rc_confirmed) + len(ad_confirmed) + len(dc_confirmed)
        total_rejected      = len(rc_rejected)  + len(ad_rejected)  + len(dc_rejected)
        total_uncertain     = len(rc_uncertain) + len(ad_uncertain) + len(dc_uncertain)
        total_det_only      = len(rc_det_only)  + len(ad_det_only)  + len(dc_det_only)
        total_llm_suggested = total_confirmed + total_rejected + total_uncertain
        total_needs_review  = total_uncertain + total_rejected
        overall_accuracy_pct = f"{total_confirmed / max(total_llm_suggested, 1):.0%}"

        # Per-layer precision helpers
        def _precision(conf, total): return f"{conf / max(total, 1):.0%}"
        def _recall(conf, det): return f"{conf / max(conf + det, 1):.0%}"

        print(f"   [OK] Loaded {len(all_links)} links | Req→Code: {len(req_code_links)}, Arch→Design: {len(arch_design_links)}, Design→Code: {len(design_code_links)}", flush=True, file=sys.stderr)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        _unlinked_count = len(unlinked_code_names)
        _unlinked_card_class = "unlinked-gap" if _unlinked_count > 0 else "confirmed"

        # Unit test summary counts for Per-Layer Breakdown
        _ut_confirmed_count  = len([t for t in _all_test_results if t["status"] == "Passed"])
        _ut_review_count     = len([t for t in _all_test_results if t["status"] != "Passed"])

        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>V-Model Cross-Verification Report</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #34495e; margin-top: 30px; border-left: 4px solid #3498db; padding-left: 10px; }}
        .goal-box {{ background: #eaf4fb; border-left: 4px solid #2980b9; padding: 12px 16px; border-radius: 4px; margin: 16px 0; font-size: 0.95em; color: #2c3e50; }}
        .summary-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin: 20px 0; }}
        .summary-card {{ color: white; padding: 20px; border-radius: 8px; }}
        .summary-card.confirmed {{ background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }}
        .summary-card.needs-review {{ background: linear-gradient(135deg, #f7971e 0%, #ffd200 100%); }}
        .summary-card.unlinked-gap {{ background: linear-gradient(135deg, #c0392b 0%, #e74c3c 100%); }}
        .summary-card h3 {{ margin: 0 0 8px 0; font-size: 13px; opacity: 0.9; text-transform: uppercase; letter-spacing: 0.5px; }}
        .summary-card .value {{ font-size: 40px; font-weight: bold; }}
        .summary-card p {{ margin: 6px 0 0 0; font-size: 12px; opacity: 0.85; }}
        .metrics {{ background: #ecf0f1; padding: 16px 20px; border-radius: 8px; margin: 20px 0; }}
        .metrics table {{ width: 100%; border-collapse: collapse; }}
        .metrics th {{ text-align: left; padding: 10px; background: #34495e; color: white; font-size: 13px; }}
        .metrics td {{ padding: 10px; border-bottom: 1px solid #bdc3c7; font-size: 13px; }}
        .link-table {{ width: 100%; border-collapse: collapse; margin: 12px 0; }}
        .link-table th {{ background: #34495e; color: white; padding: 10px 12px; text-align: left; font-size: 12px; }}
        .link-table td {{ padding: 9px 12px; border-bottom: 1px solid #ecf0f1; font-size: 13px; vertical-align: top; }}
        .link-table tr:hover {{ background: #f8f9fa; }}
        .badge {{ display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: bold; }}
        .badge.confirmed {{ background: #27ae60; color: white; }}
        .badge.review {{ background: #e67e22; color: white; }}
        .badge.type {{ background: #ecf0f1; color: #2c3e50; }}
        .evidence {{ font-size: 11px; color: #555; line-height: 1.6; }}
        .conf-bar {{ width: 80px; height: 8px; background: #ecf0f1; border-radius: 4px; overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 4px; }}
        .conf-fill {{ height: 100%; background: linear-gradient(90deg, #e74c3c 0%, #f39c12 50%, #27ae60 100%); }}
        .section {{ margin: 24px 0; padding: 18px 20px; border: 1px solid #ecf0f1; border-radius: 8px; }}
        .alert {{ padding: 10px 14px; border-radius: 4px; margin-bottom: 12px; font-size: 13px; }}
        .alert.info {{ background: #d1ecf1; border-left: 4px solid #17a2b8; }}
        .alert.warning {{ background: #fff3cd; border-left: 4px solid #ffc107; }}
        details summary {{ cursor: pointer; list-style: none; user-select: none; }}
        details summary::-webkit-details-marker {{ display: none; }}
        .section-summary {{ display: flex; align-items: center; justify-content: space-between; padding: 4px 0; }}
        .section-summary h2 {{ margin: 0; }}
        .section-toggle {{ font-size: 12px; color: #888; white-space: nowrap; margin-left: 12px; }}
        .note {{ font-size: 11px; color: #888; font-style: italic; margin-top: 6px; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Traceability Review Report</h1>
        <p style="color:#888; font-size:13px;"><strong>Generated:</strong> {timestamp}</p>
        <p style="color:#555; font-size:0.93em; margin-bottom:16px;">LLM-suggested traceability links verified against deterministic evidence. Links marked <strong>Needs Review</strong> require manual inspection.</p>

        <p style="color:#888; font-size:0.85em; margin-bottom:20px;">Covers {total_llm_suggested} LLM-verified links across Requirements&rarr;Code, Architecture&rarr;Design, and Design&rarr;Code layers, plus deterministic unit test evidence derived from <code>@pytest.mark.requirement</code> markers.</p>

        <div class="summary-grid">
            <div class="summary-card confirmed">
                <h3>Confirmed</h3>
                <div class="value">{total_confirmed}</div>
                <p>LLM + deterministic evidence agree &mdash; no action needed</p>
            </div>
            <div class="summary-card needs-review">
                <h3>Needs Engineering Review</h3>
                <div class="value">{total_needs_review}</div>
                <p>Uncertain ({total_uncertain}) + low det. evidence ({total_rejected}) &mdash; human sign-off needed</p>
            </div>
            <div class="summary-card {_unlinked_card_class}">
                <h3>Unlinked Artifacts</h3>
                <div class="value">{_unlinked_count}</div>
                <p>Code elements with no LLM-generated design&rarr;code link</p>
            </div>
        </div>

        <div class="metrics">
            <h3 style="margin-top:0;">Per-Layer Breakdown</h3>
            <table>
                <tr>
                    <th>Layer</th>
                    <th>LLM Suggested</th>
                    <th style="color:#a8e6cf;">Confirmed</th>
                    <th style="color:#ffd200;">Needs Review</th>
                </tr>
                <tr>
                    <td><strong>Requirements &rarr; Code</strong></td>
                    <td>{len(rc_confirmed) + len(rc_uncertain) + len(rc_rejected)}</td>
                    <td style="color:#27ae60; font-weight:bold;">{len(rc_confirmed)}</td>
                    <td style="color:#e67e22; font-weight:bold;">{len(rc_uncertain) + len(rc_rejected)}</td>
                </tr>
                <tr>
                    <td>
                        <strong>Arch &rarr; Design</strong>
                        <div class="note">Structural decomposition links have limited text evidence by nature &mdash; low det. score here does not imply incorrect LLM suggestion.</div>
                    </td>
                    <td>{len(ad_confirmed) + len(ad_uncertain) + len(ad_rejected)}</td>
                    <td style="color:#27ae60; font-weight:bold;">{len(ad_confirmed)}</td>
                    <td style="color:#e67e22; font-weight:bold;">{len(ad_uncertain) + len(ad_rejected)}</td>
                </tr>
                <tr>
                    <td><strong>Design &rarr; Code</strong></td>
                    <td>{len(dc_confirmed) + len(dc_uncertain) + len(dc_rejected)}</td>
                    <td style="color:#27ae60; font-weight:bold;">{len(dc_confirmed)}</td>
                    <td style="color:#e67e22; font-weight:bold;">{len(dc_uncertain) + len(dc_rejected)}</td>
                </tr>
                <tr>
                    <td>
                        <strong>Unit Tests &rarr; Requirements &rarr; Code</strong>
                        <div class="note">Deterministic: derived from <code>@pytest.mark.requirement</code> markers. Failing tests require action.</div>
                    </td>
                    <td>{len(_all_test_results)}</td>
                    <td style="color:#27ae60; font-weight:bold;">{_ut_confirmed_count}</td>
                    <td style="color:#e67e22; font-weight:bold;">{_ut_review_count}</td>
                </tr>
            </table>
        </div>
"""

        # ── Helper: build link table rows ─────────────────────────────────────
        def _link_rows(links, badge_class, why_flagged=""):
            rows = ""
            for lnk in links[:50]:
                llm_conf  = lnk.get("llm_confidence", 0) * 100
                src_id    = lnk.get("source_id", "")
                src_name  = lnk.get("source_name", "")
                tgt_name  = lnk.get("target_name", "")
                tgt_type  = lnk.get("target_type", "")
                # Filter out self-referential LLM confidence from deterministic evidence
                raw_ev = lnk.get("deterministic_evidence", [])
                evidence = [e for e in raw_ev if "LLM confidence" not in e]
                ev_html  = "<div class='evidence'>" + "<br/>".join(evidence[:4]) + "</div>" if evidence else "<span style='color:#aaa;font-size:11px;'>none</span>"
                conf_bar = (
                    "<div class='conf-bar'><div class='conf-fill' style='width:" + f"{llm_conf:.0f}" + "%'></div></div>"
                    + f"<span style='font-size:12px;'>{llm_conf:.0f}%</span>"
                )
                row = (
                    "<tr>"
                    "<td><strong>" + src_id + "</strong>"
                    + ("<br/><small style='color:#888;'>" + src_name[:60] + "</small>" if src_name else "")
                    + "</td>"
                    "<td><span class='badge type'>" + tgt_type + "</span><br/><strong>" + tgt_name + "</strong></td>"
                    "<td style='white-space:nowrap;'>" + conf_bar + "</td>"
                    "<td>" + ev_html + "</td>"
                )
                if why_flagged:
                    row += "<td style='font-size:11px; color:#888;'>" + why_flagged + "</td>"
                row += "</tr>"
                rows += row
            return rows

        # ── Helper: render one V-model layer section ───────────────────────────
        def _render_layer_section(layer_label, confirmed_links, uncertain_links, rejected_links):
            out  = ""
            review_links = uncertain_links + rejected_links

            # 1. Needs Engineering Review — shown first
            if review_links:
                rows = ""
                for lnk in review_links[:50]:
                    status = lnk.get("verification_status", "")
                    if status == "UNCERTAIN":
                        why = "Partial deterministic evidence — verify link is intentional"
                    else:
                        why = "No text evidence found — may be a valid structural link"
                    rows += _link_rows([lnk], "review", why_flagged=why)

                out += (
                    "<div class='section' style='border-left:4px solid #f39c12;'>"
                    "<details open>"
                    "<summary class='section-summary'>"
                    "<h2 style='color:#e67e22;'>" + layer_label + " &mdash; Needs Engineering Review (" + str(len(review_links)) + ")</h2>"
                    "<span class='section-toggle'>Click to collapse &#9650;</span>"
                    "</summary>"
                    ""
                    "<table class='link-table'><thead><tr>"
                    "<th>Source</th><th>Target</th><th>LLM Confidence</th><th>Deterministic Evidence</th><th>Why Flagged</th>"
                    "</tr></thead>"
                    "<tbody>" + rows + "</tbody></table>"
                    "</details></div>"
                )

            # 2. Confirmed — collapsed by default
            if confirmed_links:
                conf_rows = _link_rows(confirmed_links, "confirmed")
                out += (
                    "<div class='section' style='border-left:4px solid #27ae60;'>"
                    "<details>"
                    "<summary class='section-summary'>"
                    "<h2 style='color:#27ae60; margin:0;'>&#10003; " + layer_label + " &mdash; Confirmed (" + str(len(confirmed_links)) + ")</h2>"
                    "<span class='section-toggle'>Click to expand &#9660;</span>"
                    "</summary>"
                    "<table class='link-table' style='margin-top:12px;'><thead><tr>"
                    "<th>Source</th><th>Target</th><th>LLM Confidence</th><th>Deterministic Evidence</th>"
                    "</tr></thead>"
                    "<tbody>" + conf_rows + "</tbody></table>"
                    "</details></div>"
                )

            if not (confirmed_links or review_links):
                out += "<div class='section'><p style='color:#aaa;'>No links found for this layer.</p></div>"

            return out

        html += _render_layer_section("Requirements &rarr; Code", rc_confirmed, rc_uncertain, rc_rejected)
        html += _render_layer_section("Architecture &rarr; Design",       ad_confirmed, ad_uncertain, ad_rejected)
        html += _render_layer_section("Design &rarr; Code",               dc_confirmed, dc_uncertain, dc_rejected)

        # Unlinked artifacts section
        if unlinked_code_names:
            _ul_items = "".join(
                "<li style='padding:4px 0; font-size:13px;'><strong>" + name + "</strong></li>"
                for name in unlinked_code_names
            )
            html += (
                "<div class='section' style='border-left:4px solid #e74c3c;'>"
                "<details open>"
                "<summary class='section-summary'>"
                "<h2 style='color:#c0392b; margin:0;'>Unlinked Code Elements (" + str(len(unlinked_code_names)) + ")</h2>"
                "<span class='section-toggle'>Click to collapse &#9650;</span>"
                "</summary>"
                "<div class='alert warning' style='margin-top:12px;'>The following code elements have no LLM-generated design&rarr;code link. "
                "They will appear as open gaps in the final report. "
                "Add a design element in the spec or add a traceability annotation to resolve.</div>"
                "<ul style='margin:0; padding-left:20px;'>" + _ul_items + "</ul>"
                "</details>"
                "</div>"
            )

        # ── Unit Test Evidence section ───────────────────────────────────────
        _test_results = _all_test_results
        _vr_code_test_links = _all_code_test_links

        if _test_results:
            # Aggregate per requirement
            from collections import defaultdict
            _tr_by_req: dict = defaultdict(lambda: {"passed": 0, "bug": 0, "error": 0, "bugs": [], "tests": []})
            for _t in _test_results:
                _rid = _t["requirement_id"]
                _st = _t["status"]
                _tr_by_req[_rid]["tests"].append(_t["test_name"])
                if _st == "Passed":
                    _tr_by_req[_rid]["passed"] += 1
                elif _st == "Failed (Bug)":
                    _tr_by_req[_rid]["bug"] += 1
                    _tr_by_req[_rid]["bugs"].append((_t["test_name"], _t["notes"]))
                elif _st == "Failed (Test Error)":
                    _tr_by_req[_rid]["error"] += 1

            _run_session = _test_results[0]["run_session"] if _test_results else ""
            _run_ts = _test_results[0]["run_timestamp"] if _test_results else ""

            def _req_result_cell(d):
                total = d["passed"] + d["bug"] + d["error"]
                parts = [f"{d['passed']}/{total} Passed"]
                if d["bug"]:
                    parts.append(f'<span style="color:#c0392b;font-weight:600;">{d["bug"]} Bug</span>')
                if d["error"]:
                    parts.append(f'<span style="color:#888;">{d["error"]} Excl.</span>')
                return " &middot; ".join(parts)

            _tr_rows = "".join(
                f"<tr>"
                f"<td><strong>{_rid}</strong></td>"
                f"<td style='text-align:center;'>{_tr_by_req[_rid]['passed'] + _tr_by_req[_rid]['bug'] + _tr_by_req[_rid]['error']}</td>"
                f"<td style='text-align:center; color:#27ae60; font-weight:600;'>{_tr_by_req[_rid]['passed']}</td>"
                f"<td style='text-align:center; color:#c0392b; font-weight:600;'>{_tr_by_req[_rid]['bug'] or '&mdash;'}</td>"
                f"<td style='text-align:center; color:#888;'>{_tr_by_req[_rid]['error'] or '&mdash;'}</td>"
                f"</tr>"
                for _rid in sorted(_tr_by_req)
            )

            _bug_notes = ""
            for _rid in sorted(_tr_by_req):
                for _tname, _tnote in _tr_by_req[_rid]["bugs"]:
                    _bug_notes += (
                        f"<div style='padding:8px 10px; background:#fff5f5; border-left:3px solid #c0392b;"
                        f" margin-bottom:6px; font-size:12px;'>"
                        f"<strong>{_rid}</strong> &middot; <code>{_tname}</code><br/>"
                        f"<span style='color:#c0392b;'>{_tnote}</span></div>"
                    )

            # Build Source Code ↔ Unit Tests deterministically:
            # test → requirement (via @pytest.mark.requirement marker stored in test_results)
            #      → code elements (via LLM-verified req→code links already in all_links)
            _req_to_code: dict = defaultdict(list)
            for _lnk in all_links:
                _src_id = _lnk.get("source_id") or _lnk.get("source_name", "")
                _tgt = _lnk.get("target_name", "")
                if _src_id and _tgt and _tgt not in _req_to_code[_src_id]:
                    _req_to_code[_src_id].append(_tgt)

            _ct_rows = ""
            for _t in sorted(_test_results, key=lambda x: (x["requirement_id"], x["test_name"])):
                _tname = _t["test_name"]
                _rid = _t["requirement_id"]
                _st = _t["status"]
                _st_color = "#c0392b" if _st == "Failed (Bug)" else ("#888" if _st == "Failed (Test Error)" else "#27ae60")
                _code_els = _req_to_code.get(_rid, [])
                _code_cell = (
                    "<details onclick='event.stopPropagation()'>"
                    f"<summary style='cursor:pointer; color:#2980b9;'>{len(_code_els)} element{'s' if len(_code_els) != 1 else ''}</summary>"
                    + "".join(f"<div style='font-size:11px; font-family:monospace; padding:1px 0;'>{_ce}</div>" for _ce in _code_els)
                    + "</details>"
                ) if _code_els else "<span style='color:#aaa; font-size:11px;'>No linked code</span>"
                _ct_rows += (
                    f"<tr>"
                    f"<td><code style='font-size:11px;'>{_tname}</code></td>"
                    f"<td style='text-align:center;'><strong>{_rid}</strong></td>"
                    f"<td>{_code_cell}</td>"
                    f"<td style='color:{_st_color}; font-weight:600; text-align:center;'>{_st}</td>"
                    f"</tr>"
                )

            html += f"""
    <div class="section">
        <div class="section-summary">
            <h2 style="border-left-color:#2980b9; margin-top:0;">Source Code &#8596; Unit Tests</h2>
        </div>
        <table class="link-table" style="margin-top:12px;">
            <tr>
                <th>Test</th>
                <th style="text-align:center; width:90px;">Covers Req</th>
                <th>Code Elements Exercised</th>
                <th style="text-align:center; width:110px;">Status</th>
            </tr>
            {_ct_rows if _ct_rows else "<tr><td colspan='4' style='color:#aaa; text-align:center;'>No test results found.</td></tr>"}
        </table>
    </div>
    <div class="section">
        <div class="section-summary">
            <h2 style="border-left-color:#27ae60; margin-top:0;">Unit Test Evidence</h2>
        </div>
        <table class="link-table" style="margin-top:12px;">
            <tr>
                <th>Requirement</th>
                <th style="text-align:center; width:80px;">Unit Tests</th>
                <th style="text-align:center; width:80px;">Passed</th>
                <th style="text-align:center; width:100px;">Failed (Bug)</th>
                <th style="text-align:center; width:110px;">Excl. (Test Error)</th>
            </tr>
            {_tr_rows}
        </table>
        {"<h4 style='margin-top:16px; color:#c0392b;'>Source Code Issues</h4>" + _bug_notes if _bug_notes else ""}
    </div>"""
        else:
            html += """
    <div class="section">
        <div class="alert info">No test results available. Run the testing pipeline first.</div>
    </div>"""

        html += """
    </div>
    <script>
        document.querySelectorAll('details').forEach(function(d) {
            d.addEventListener('toggle', function() {
                var span = d.querySelector('summary .section-toggle');
                if (span) {
                    span.innerHTML = d.open ? 'Click to collapse &#9650;' : 'Click to expand &#9660;';
                }
            });
        });
    </script>
</body>
</html>
"""

        # Write HTML file
        output_path = _normalize_path(output_path)
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html)

        print(f"   [OK] Verification report saved: {output_file.absolute()}", flush=True, file=sys.stderr)

        return_stats = {
            "total_links": len(all_links),
            "req_code": {"confirmed": len(rc_confirmed), "uncertain": len(rc_uncertain), "rejected": len(rc_rejected), "missed": len(rc_det_only)},
            "arch_design": {"confirmed": len(ad_confirmed), "uncertain": len(ad_uncertain), "rejected": len(ad_rejected), "missed": len(ad_det_only)},
            "design_code": {"confirmed": len(dc_confirmed), "uncertain": len(dc_uncertain), "rejected": len(dc_rejected), "missed": len(dc_det_only)},
        }
        return _ensure_dict_return({
            "status": "success",
            "report_path": output_path,
            "timestamp": timestamp,
            "statistics": return_stats,
            "user_message": f"Verification report generated: {output_path}"
        }, "generate_verification_html_report")

    except Exception as e:
        error_msg = f"Failed to generate verification report: {str(e)}"
        print(f"   [ERROR] {error_msg}", flush=True, file=sys.stderr)
        import traceback
        traceback.print_exc()
        return _ensure_dict_return({"error": error_msg}, "generate_verification_html_report")


@mcp.tool()
def generate_final_rectified_report(
    db_path: str,
    output_path: str
) -> Dict[str, Any]:
    """
    Generate final rectified traceability matrix HTML report.
    Includes: Sticky header, Export PDF, Back to top, Full matrix table, Coverage sections.

    Args:
        db_path: Path to SQLite database containing traceability data
        output_path: Path to save final HTML report

    Returns:
        Report generation status with file path
    """
    print(f"\n[REPORT] Generating Final Rectified Report...", flush=True, file=sys.stderr)

    try:
        # Load all data from database
        db_path = _normalize_path(db_path)
        print(f"   [LOAD] Reading data from database: {db_path}", flush=True, file=sys.stderr)
        db = TraceabilityDatabaseLLM(db_path)

        # Get all data from database
        final_links = db.get_traceability_links()
        requirements = db.get_requirements()
        architecture_blocks = db.get_architecture_blocks()
        design_elements = db.get_design_elements()
        code_elements = db.get_code_elements()
        traceability_map = db.get_traceability_map()
        session = db.get_latest_session()
        unit_test_results = db.get_test_results()
        code_test_links = db.get_code_test_links()
        print(f"   [OK] Loaded {len(unit_test_results)} unit test results, {len(code_test_links)} code↔test links", flush=True, file=sys.stderr)
        db.close()

        # Get statistics and metrics from session
        stats = {
            "confirmed_count": session.get("confirmed_count", 0),
            "uncertain_count": session.get("uncertain_count", 0),
            "rejected_count": session.get("rejected_count", 0),
            "deterministic_only_count": session.get("deterministic_only_count", 0),
            "total_llm_suggestions": session.get("total_llm_suggestions", 0),
            "total_final_links": len(final_links)
        }
        metrics = {
            "precision": session.get("precision", 0),
            "recall": session.get("recall", 0),
            "f1_score": session.get("f1_score", 0)
        }

        # Categorize links for breakdown
        breakdown = {
            "confirmed": [l for l in final_links if l.get("verification_status") == "CONFIRMED"],
            "uncertain": [l for l in final_links if l.get("verification_status") == "UNCERTAIN"],
            "rejected": [l for l in final_links if l.get("verification_status") == "REJECTED"],
            "deterministic_only": [l for l in final_links if l.get("llm_missed", False)]
        }

        print(f"   [OK] Loaded {len(requirements)} requirements", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(architecture_blocks)} architecture blocks", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(design_elements)} design elements", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(code_elements)} code elements", flush=True, file=sys.stderr)
        print(f"   [OK] Loaded {len(final_links)} traceability links", flush=True, file=sys.stderr)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # ========== BUILD V-MODEL LINKS ==========
        # Build intermediate links between V-Model layers
        all_vmodel_links = []

        # 1. Requirements → Architecture (from allocatedRequirements)
        req_to_arch_links = []
        for arch in architecture_blocks:
            arch_name = arch.get("name", "")
            for req_id in arch.get("allocated_requirements", []):
                req = next((r for r in requirements if r.get("id") == req_id), None)
                if req:
                    req_to_arch_links.append({
                        "source_type": "requirement",
                        "source_id": req.get("id", ""),
                        "source_name": req.get("name", "") or req.get("id", ""),
                        "target_type": "architecture_block",
                        "target_id": arch.get("id", ""),
                        "target_name": arch_name,
                        "link_type": "requirement_to_architecture",
                        "confidence": "HIGH"
                    })

        # 2. Architecture → Design (use LLM-generated links from database)
        # Build design element name → specific type lookup (interface, interaction, data_type, etc.)
        _design_type_map = {d.get("name", ""): d.get("type", "design_element") for d in design_elements}
        # Exclude data_type design elements (Pydantic DTOs) — consistent with code-coverage exclusion
        _data_type_names = {d.get("name", "") for d in design_elements if d.get("type") == "data_type"}
        arch_to_design_links = [
            l for l in final_links
            if l.get("link_type") == "architecture_to_design"
            and l.get("target_name", "") not in _data_type_names
        ]
        print(f"   [OK] Found {len(arch_to_design_links)} LLM architecture→design links (data_types excluded)", flush=True, file=sys.stderr)

        # 3. Design → Code (use LLM-generated links from database)
        design_to_code_links = [l for l in final_links if l.get("link_type") == "design_to_code"]
        print(f"   [OK] Found {len(design_to_code_links)} LLM design→code links", flush=True, file=sys.stderr)

        # 4. Requirements → Design (derived transitively via Req→Arch→Design chain)
        #    Avoids cartesian product; only links requirements whose architecture block
        #    has a corresponding design element. data_type elements are excluded.
        req_to_design_links = []
        _arch_to_designs: dict = {}
        for _lnk in arch_to_design_links:
            _arch_id = _lnk.get("source_id") or _lnk.get("source_name")
            _tgt_name = _lnk.get("target_name", "")
            _des_entry = {
                "id": _lnk.get("target_id", ""),
                "name": _tgt_name,
                "type": _design_type_map.get(_tgt_name, "design_element"),
            }
            _arch_to_designs.setdefault(_arch_id, []).append(_des_entry)

        _seen_req_design: set = set()
        for _req_arch_lnk in req_to_arch_links:
            _req_id = _req_arch_lnk.get("source_id", "")
            _req_name = _req_arch_lnk.get("source_name", "") or _req_id
            _arch_id = _req_arch_lnk.get("target_id") or _req_arch_lnk.get("target_name", "")
            for _des in _arch_to_designs.get(_arch_id, []):
                if _des.get("type") == "data_type":  # exclude Pydantic DTOs
                    continue
                _key = (_req_id, _des["id"])
                if _key in _seen_req_design:
                    continue
                _seen_req_design.add(_key)
                req_to_design_links.append({
                    "source_type": "requirement",
                    "source_id": _req_id,
                    "source_name": _req_name,
                    "target_type": _des.get("type", "design_element"),
                    "target_id": _des["id"],
                    "target_name": _des["name"],
                    "link_type": "requirement_to_design",
                    "confidence": "HIGH"
                })

        # 5. Requirements → Code (from final_links - ONLY requirement_to_code links)
        req_to_code_links = []
        for link in final_links:
            # Only include actual requirement→code links, not architecture or design links
            if link.get("link_type") != "requirement_to_code":
                continue
            req_to_code_links.append({
                "source_type": "requirement",
                "source_id": link.get("source_id", ""),
                "source_name": link.get("source_name", "") or link.get("source_id", ""),
                "target_type": link.get("target_type", "class"),
                "target_id": link.get("target_id", ""),
                "target_name": link.get("target_name", ""),
                "link_type": "requirement_to_code",
                "confidence": "HIGH" if link.get("verification_status") == "CONFIRMED" else "MEDIUM",
                "verification_status": link.get("verification_status", "DETERMINISTIC_ONLY")
            })

        # Enrich link dicts with specific design element types (replaces generic "design_element" from DB)
        for _lnk in arch_to_design_links:
            _lnk["target_type"] = _design_type_map.get(_lnk.get("target_name", ""), "design_element")
        for _lnk in design_to_code_links:
            _lnk["source_type"] = _design_type_map.get(_lnk.get("source_name", ""), "design_element")
        for _lnk in req_to_design_links:
            _lnk["target_type"] = _design_type_map.get(_lnk.get("target_name", ""), "design_element")

        # Combine all V-Model links
        all_vmodel_links = req_to_arch_links + arch_to_design_links + design_to_code_links + req_to_design_links + req_to_code_links

        # Build lookup: code element name → file path (for Design↔Code table)
        code_file_map = {c.get("name", ""): c.get("file", "") for c in code_elements}

        # ========== CALCULATE V-MODEL COVERAGE (TRUE FORWARD/BACKWARD) ==========
        
        # Build lookup maps for traversing links
        req_to_arch = {}  # req_id -> [arch_ids]
        arch_to_req = {}  # arch_id -> [req_ids]
        arch_to_design = {}  # arch_id -> [design_ids]
        design_to_arch = {}  # design_id -> [arch_ids]
        design_to_code = {}  # design_id -> [code_names]
        code_to_design = {}  # code_name -> [design_ids]
        
        design_types = ["design", "design_element", "interface", "data_type", "interaction", "state_machine", "component"]
        
        # Build link maps from all V-Model links
        for link in all_vmodel_links:
            src_id = link.get("source_id")
            src_type = link.get("source_type", "")
            tgt_id = link.get("target_id")
            tgt_type = link.get("target_type", "")
            tgt_name = link.get("target_name", tgt_id)
            link_type = link.get("link_type", "")
            
            # Requirement ↔ Architecture
            if src_type == "requirement" and tgt_type == "architecture_block":
                req_to_arch.setdefault(src_id, []).append(tgt_id)
                arch_to_req.setdefault(tgt_id, []).append(src_id)
            elif src_type == "architecture_block" and tgt_type == "requirement":
                arch_to_req.setdefault(src_id, []).append(tgt_id)
                req_to_arch.setdefault(tgt_id, []).append(src_id)
            
            # Architecture ↔ Design
            if src_type == "architecture_block" and tgt_type in design_types:
                arch_to_design.setdefault(src_id, []).append(tgt_id)
                design_to_arch.setdefault(tgt_id, []).append(src_id)
            elif src_type in design_types and tgt_type == "architecture_block":
                design_to_arch.setdefault(src_id, []).append(tgt_id)
                arch_to_design.setdefault(tgt_id, []).append(src_id)
            
            # Design → Code
            if link_type == "design_to_code" or (src_type in design_types and tgt_type == "code"):
                design_to_code.setdefault(src_id, []).append(tgt_name)
                code_to_design.setdefault(tgt_name, []).append(src_id)
        
        # Also process final_links for code traceability
        for link in final_links:
            code_name = link.get("target_name")
            req_id = link.get("source_id")
            # Try to infer design from requirement via architecture
            if req_id and code_name:
                code_to_design.setdefault(code_name, [])

        # ========== FORWARD COMPLETENESS ==========
        # Requirements: Can reach code? (req → arch → design → code)
        reqs_forward_complete = set()
        for req in requirements:
            req_id = req.get("id")
            # Check if this requirement can reach code
            if req_id in req_to_arch:
                for arch_id in req_to_arch[req_id]:
                    if arch_id in arch_to_design:
                        for design_id in arch_to_design[arch_id]:
                            if design_id in design_to_code:
                                reqs_forward_complete.add(req_id)
                                break
                        if req_id in reqs_forward_complete:
                            break
        
        # Architecture: Can reach code? (arch → design → code)
        arch_forward_complete = set()
        for arch in architecture_blocks:
            arch_id = arch.get("id")
            if arch_id in arch_to_design:
                for design_id in arch_to_design[arch_id]:
                    if design_id in design_to_code:
                        arch_forward_complete.add(arch_id)
                        break
        
        # Design: Can reach code? (design → code)
        design_forward_complete = set()
        for design in design_elements:
            design_id = design.get("id")
            if design_id in design_to_code:
                design_forward_complete.add(design_id)
        
        # ========== BACKWARD COMPLETENESS ==========
        # Code: Can reach requirements via full V-model chain only (code → design → arch → req)
        code_backward_complete = set()
        for code in code_elements:
            code_name = code.get("name")
            # Only full V-model chain counts: code → design → arch → req
            if code_name in code_to_design:
                for design_id in code_to_design[code_name]:
                    if design_id in design_to_arch:
                        for arch_id in design_to_arch[design_id]:
                            if arch_id in arch_to_req:
                                code_backward_complete.add(code_name)
                                break
                        if code_name in code_backward_complete:
                            break
        
        # Design: Can reach requirements? (design → arch → req)
        design_backward_complete = set()
        for design in design_elements:
            design_id = design.get("id")
            if design_id in design_to_arch:
                for arch_id in design_to_arch[design_id]:
                    if arch_id in arch_to_req:
                        design_backward_complete.add(design_id)
                        break
        
        # Architecture: Can reach requirements? (arch → req)
        arch_backward_complete = set()
        for arch in architecture_blocks:
            arch_id = arch.get("id")
            if arch_id in arch_to_req:
                arch_backward_complete.add(arch_id)
        
        # ========== COVERAGE STATISTICS ==========
        total_reqs = len(requirements) if requirements else 1
        total_arch = len(architecture_blocks) if architecture_blocks else 1
        # Exclude data_type design elements (Pydantic DTOs) — their code implementations
        # are intentionally not parsed, so they can never appear as covered or missing.
        traceable_design_elements = [d for d in design_elements if d.get("type") != "data_type"]
        total_design = len(traceable_design_elements) if traceable_design_elements else 1
        
        # All code elements in DB are already traceable (filtered at parse time)
        total_code = len(code_elements) if code_elements else 1
        
        # Forward coverage percentages
        reqs_forward_count = len(reqs_forward_complete)
        arch_forward_count = len(arch_forward_complete)
        design_forward_count = sum(1 for d in traceable_design_elements if d.get("id") in design_forward_complete)
        
        req_forward_pct = min(100, round((reqs_forward_count / total_reqs) * 100))
        arch_forward_pct = min(100, round((arch_forward_count / total_arch) * 100))
        design_forward_pct = min(100, round((design_forward_count / total_design) * 100))
        
        # Backward coverage percentages
        code_backward_count = len(code_backward_complete)
        design_backward_count = sum(1 for d in traceable_design_elements if d.get("id") in design_backward_complete)
        arch_backward_count = len(arch_backward_complete)
        
        code_backward_pct = min(100, round((code_backward_count / total_code) * 100))
        design_backward_pct = min(100, round((design_backward_count / total_design) * 100))
        arch_backward_pct = min(100, round((arch_backward_count / total_arch) * 100))
        
        # Overall coverage (use forward as primary)
        req_coverage_pct = req_forward_pct
        arch_coverage_pct = arch_forward_pct
        design_coverage_pct = design_forward_pct
        code_coverage_pct = code_backward_pct
        
        covered_reqs = reqs_forward_count
        covered_arch = arch_forward_count
        covered_design = design_forward_count
        covered_code = code_backward_count
        
        # Missing elements lists
        arch_missing_design_links = [a for a in architecture_blocks if a.get("id") not in arch_forward_complete]
        design_missing_code_links = [d for d in traceable_design_elements if d.get("id") not in design_forward_complete]
        
        # Detailed coverage numbers for display
        arch_to_design_coverage = arch_forward_count
        design_to_code_coverage = design_forward_count
        arch_to_design_pct = arch_forward_pct
        design_to_code_pct = design_forward_pct

        # Build coverage lists
        covered_req_list = [r for r in requirements if r.get("id") in reqs_forward_complete]
        missing_req_list = [r for r in requirements if r.get("id") not in reqs_forward_complete]
        covered_arch_list = [a for a in architecture_blocks if a.get("id") in arch_forward_complete]
        missing_arch_list = [a for a in architecture_blocks if a.get("id") not in arch_forward_complete]
        covered_design_list = [d for d in traceable_design_elements if d.get("id") in design_forward_complete]
        missing_design_list = [d for d in traceable_design_elements if d.get("id") not in design_forward_complete]
        
        # All code elements in DB are already traceable — split into traced vs untraced
        covered_code_list = [c for c in code_elements if c.get("name") in code_backward_complete]
        missing_code_list = [c for c in code_elements if c.get("name") not in code_backward_complete]

        # ========== OPEN GAP DIAGNOSIS ==========
        _pipeline_data = {
            "final_links":         final_links,
            "requirements":        requirements,
            "architecture_blocks": architecture_blocks,
            "design_elements":     design_elements,
            "code_elements":       code_elements,
            "req_to_arch":         req_to_arch,
            "arch_to_design":      arch_to_design,
            "design_to_code":      design_to_code,
            "code_to_design":      code_to_design,
            "arch_to_req":         arch_to_req,
            "design_to_arch":      design_to_arch,
            "db_path":             db_path,
        }
        gap_diagnoses = []
        for _c in missing_code_list:
            gap_diagnoses.append(_diagnose_open_gap(_c, "code", _pipeline_data))
        for _r in missing_req_list:
            gap_diagnoses.append(_diagnose_open_gap(_r, "requirement", _pipeline_data))
        for _a in missing_arch_list:
            gap_diagnoses.append(_diagnose_open_gap(_a, "architecture", _pipeline_data))
        for _d in missing_design_list:
            gap_diagnoses.append(_diagnose_open_gap(_d, "design", _pipeline_data))

        # Group links by requirement (for req-code display)
        req_groups = {}
        for link in final_links:
            req_id = link.get("source_id", "")
            if req_id not in req_groups:
                req_groups[req_id] = {
                    "name": link.get("source_name", ""),
                    "links": []
                }
            req_groups[req_id]["links"].append(link)

        # Total links = full V-model set (same as traceability matrix)
        total_links = len(all_vmodel_links)

        # Coverage score
        overall_coverage = (req_coverage_pct + arch_coverage_pct + design_coverage_pct + code_coverage_pct) / 4
        compliance_pct = min(100, round(overall_coverage))

        # ── Unit test data ───────────────────────────────────────────────────
        from collections import defaultdict as _defaultdict

        # Requirement ID → name lookup
        _req_name_map = {r["id"]: (r.get("name") or r.get("text", "")[:60]) for r in requirements}

        _tests_by_req: dict = _defaultdict(lambda: {"passed": 0, "bug": 0, "error": 0, "total": 0, "tests": []})
        _test_run_session = ""
        _test_run_ts = ""
        for _t in unit_test_results:
            _rid = _t["requirement_id"]
            _tests_by_req[_rid]["total"] += 1
            _tests_by_req[_rid]["tests"].append({"name": _t["test_name"], "status": _t["status"]})
            if _t["status"] == "Passed":
                _tests_by_req[_rid]["passed"] += 1
            elif _t["status"] == "Failed (Bug)":
                _tests_by_req[_rid]["bug"] += 1
            elif _t["status"] == "Failed (Test Error)":
                _tests_by_req[_rid]["error"] += 1
            if not _test_run_session and _t.get("run_session"):
                _test_run_session = _t["run_session"]
                _test_run_ts = _t["run_timestamp"]

        def _test_result_cell(d: dict) -> str:
            """Factual result string with expandable test names."""
            parts = [f"{d['passed']}/{d['total']} Passed"]
            if d["bug"]:
                parts.append(f'{d["bug"]} Bug')
            if d["error"]:
                parts.append(f'{d["error"]} Excl.')
            summary = " &middot; ".join(parts)
            def _tcolor(status):
                if status == "Failed (Bug)":
                    return "#c0392b"
                if status == "Failed (Test Error)":
                    return "#888"
                return "#27ae60"
            test_items = "".join(
                f"<div style='font-size:11px; padding:2px 0; font-family:monospace; color:{_tcolor(t['status'])};'>"
                f"{t['name']}</div>"
                for t in d["tests"]
            )
            return (
                f"<details onclick='event.stopPropagation()'><summary style='cursor:pointer; font-weight:600;'>{summary}</summary>"
                f"<div style='margin-top:6px;'>{test_items}</div></details>"
            )

        def _test_result_color(d: dict) -> str:
            if d["bug"]:
                return "#e67e22"
            if d["error"]:
                return "#7f8c8d"
            return "#27ae60"

        # Add unit test gaps: requirements with no unit tests assigned
        _tested_req_ids = set(_tests_by_req.keys())
        for _r in requirements:
            if _r.get("id") not in _tested_req_ids:
                gap_diagnoses.append({
                    "artifact_name": _r.get("id", ""),
                    "artifact_file": _r.get("name", ""),
                    "artifact_type": "unit test",
                    "root_causes": ["No Unit Tests"],
                    "severity": "MEDIUM",
                    "explanation": f"Requirement {_r.get('id', '')} has no unit tests in the test results.",
                    "recommended_action": "Add unit tests tagged with @pytest.mark.requirement('" + _r.get("id", "") + "').",
                })

        # Source Code ↔ Unit Tests — from LLM-generated links (direct, no requirements intermediate)
        _code_to_tests_map: dict = _defaultdict(lambda: {"tests": []})
        for _ct in code_test_links:
            _cname = _ct["code_element_name"]
            _t_entry = {"name": _ct["test_name"], "status": next(
                (t["status"] for t in unit_test_results if t["test_name"] == _ct["test_name"]), "Passed"
            )}
            if _t_entry["name"] not in [x["name"] for x in _code_to_tests_map[_cname]["tests"]]:
                _code_to_tests_map[_cname]["tests"].append(_t_entry)

        # Pre-compute HTML rows for Source Code ↔ Unit Tests accordion (final report)
        _code_test_rows_html = ""
        for _cname in sorted(_code_to_tests_map):
            _entry = _code_to_tests_map[_cname]
            _t_count = len(_entry["tests"])
            _t_items = "".join(
                f'<div style="font-size:11px; padding:1px 0; font-family:monospace; '
                f'color:{"#c0392b" if t["status"] == "Failed (Bug)" else ("#888" if t["status"] == "Failed (Test Error)" else "#27ae60")};">'
                f'{t["name"]}</div>'
                for t in _entry["tests"]
            )
            _code_test_rows_html += (
                f"<tr>"
                f"<td><strong>{_cname}</strong></td>"
                f"<td><details onclick='event.stopPropagation()'><summary style='cursor:pointer; color:#2980b9;'>{_t_count} test{'s' if _t_count != 1 else ''}</summary>"
                f"<div style='margin-top:4px;'>{_t_items}</div></details></td>"
                f"</tr>"
            )

        # Pre-compute Design↔Code table rows to avoid double-quote nesting inside f-strings
        # (Python 3.11 does not allow " inside {expr} of a double-quoted f-string)
        _design_code_rows = []
        for _lnk in design_to_code_links[:50]:
            _fpath = code_file_map.get(_lnk.get("target_name", ""), "")
            _file_cell = (
                f'<br/><small style="color: #888; font-family: monospace; font-size: 10px;">{_fpath}</small>'
                if _fpath else ""
            )
            _design_code_rows.append(
                f"<tr>"
                f"<td><strong>{_lnk.get('source_name', '')}</strong>"
                f"<br/><small style='color: #999;'>{_lnk.get('source_type', '').replace('_', ' ').title()}</small></td>"
                f"<td style='text-align: center; color: #667eea; font-weight: bold; font-size: 1.2em;'>↔</td>"
                f"<td><strong>{_lnk.get('target_name', '')}</strong>"
                f"<br/><small style='color: #999;'>{_lnk.get('target_type', '').title()}</small>"
                f"{_file_cell}</td>"
                f"</tr>"
            )
        _design_code_table_html = "".join(_design_code_rows)

        # ── Verification report cross-link ───────────────────────────────────
        _output_dir = Path(_normalize_path(output_path)).parent
        _comparison_candidates = sorted(
            _output_dir.glob("verification_report_*.html"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        _comparison_href = f"./{_comparison_candidates[0].name}" if _comparison_candidates else None

        # ── LLM link summary counts ──────────────────────────────────────────
        _llm_confirmed = stats["confirmed_count"]
        _llm_needs_review = stats["uncertain_count"] + stats["rejected_count"]

        # ── Pre-compute conditional HTML snippets (no backslashes in f-string) ─
        if _comparison_href:
            _verification_btn_html = (
                "<button class='export-btn' "
                "style='background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:white;' "
                "onclick=\"window.open('" + _comparison_href + "','_blank')\" "
                "title='Open Verification Report'>🔍 View Verification Report</button>"
            )
            _verification_link_html = (
                "&nbsp;&middot;&nbsp;<a href='" + _comparison_href + "' "
                "target='_blank' style='color:#667eea;'>View Verification Report →</a>"
            )
        else:
            _verification_btn_html = ""
            _verification_link_html = ""

        # Pre-compute Source Code ↔ Unit Tests accordion HTML (avoids backslash in outer f-string expression)
        _no_code_test_row = "<tr><td colspan='2' style='color:#aaa; text-align:center;'>No LLM code&harr;test links found &mdash; re-run the LLM analysis step.</td></tr>"
        if _tests_by_req:
            _code_tests_count = len(_code_to_tests_map)
            _code_tests_plural = "s" if _code_tests_count != 1 else ""
            _sc_ut_accordion_html = (
                "<!-- Source Code \u2194 Unit Tests -->"
                "<div class=\"aspice-req-item\" onclick=\"toggleAspiceSection('code-tests')\">"
                "<div class=\"aspice-req-header\"><div style=\"flex: 1;\">"
                "<div class=\"aspice-req-title\">Source Code &#8596; Unit Tests <span class=\"expand-icon\" id=\"icon-code-tests\">&#9658;</span></div>"
                "<div class=\"aspice-req-desc\">LLM-generated direct code element&harr;unit test links</div>"
                f"<div style=\"margin-top: 10px;\"><span class=\"stat-value\">{_code_tests_count} code element{_code_tests_plural}</span></div>"
                "</div></div>"
                "<div class=\"aspice-links-detail\" id=\"links-code-tests\">"
                "<table>"
                "<tr>"
                "<th>Source Code Element</th>"
                "<th>Unit Tests</th>"
                "</tr>"
                + (_code_test_rows_html if _code_test_rows_html else _no_code_test_row) +
                "</table>"
                "</div>"
                "</div>"
            )
        else:
            _sc_ut_accordion_html = ""

        # Pre-compute Requirements ↔ Unit Tests accordion rows HTML (avoids backslash in outer f-string expression)
        _req_ut_rows_html = "".join(
            "<tr>"
            "<td><strong>" + _rid + "</strong><br/><small style='color:#666; font-weight:400;'>" + _req_name_map.get(_rid, "") + "</small></td>"
            "<td style='text-align:center;'>" + str(_tests_by_req[_rid]["total"]) + "</td>"
            "<td style='color:" + _test_result_color(_tests_by_req[_rid]) + ";'>" + _test_result_cell(_tests_by_req[_rid]) + "</td>"
            "</tr>"
            for _rid in sorted(_tests_by_req)
        )
        _ut_count = len(unit_test_results)
        _ut_plural = "s" if _ut_count != 1 else ""
        if _tests_by_req:
            _req_ut_accordion_html = (
                "<!-- Requirements \u2194 Unit Tests -->"
                "<div class=\"aspice-req-item\" onclick=\"toggleAspiceSection('req-tests')\">"
                "<div class=\"aspice-req-header\"><div style=\"flex: 1;\">"
                "<div class=\"aspice-req-title\">Requirements &#8596; Unit Tests <span class=\"expand-icon\" id=\"icon-req-tests\">&#9658;</span></div>"
                "<div class=\"aspice-req-desc\">Unit test execution results per requirement</div>"
                f"<div style=\"margin-top: 10px;\"><span class=\"stat-value\">{_ut_count} unit test{_ut_plural}</span></div>"
                "</div></div>"
                "<div class=\"aspice-links-detail\" id=\"links-req-tests\">"
                "<table>"
                "<tr>"
                "<th>Requirement</th>"
                "<th style=\"text-align:center; width:80px;\">Unit Tests</th>"
                "<th>Result</th>"
                "</tr>"
                + _req_ut_rows_html +
                "</table>"
                "<p style=\"margin-top:10px; font-size:11px; color:#888;\">"
                "Excl. = Failed (Test Error) &mdash; test infra issue, excluded from result. "
                "Bug = Failed (Bug) &mdash; source code did not satisfy the contract."
                "</p>"
                "</div>"
                "</div>"
            )
        else:
            _req_ut_accordion_html = ""

        # Pre-compute Unit Test Coverage rows HTML to avoid backslash in f-string expression
        _ut_coverage_rows_html = "".join(
            "<tr>"
            "<td><strong>" + _rid + "</strong><br/><small style='color:#666;'>" + _req_name_map.get(_rid, "") + "</small></td>"
            "<td style='text-align:center;'>" + str(_tests_by_req[_rid]["total"]) + "</td>"
            "<td style='text-align:center; color:#27ae60; font-weight:600;'>" + str(_tests_by_req[_rid]["passed"]) + "</td>"
            "<td style='text-align:center; color:#c0392b; font-weight:600;'>" + (str(_tests_by_req[_rid]["bug"]) if _tests_by_req[_rid]["bug"] else "&mdash;") + "</td>"
            "<td style='text-align:center; color:#888;'>" + (str(_tests_by_req[_rid]["error"]) if _tests_by_req[_rid]["error"] else "&mdash;") + "</td>"
            "</tr>"
            for _rid in sorted(_tests_by_req)
        )

        # Pre-compute Unit Test Coverage accordion HTML (avoids backslash in outer f-string expression)
        _ut_coverage_pct = round(100 * len(_tests_by_req) / max(len(requirements), 1))
        _ut_req_plural = "s" if len(_tests_by_req) != 1 else ""
        if _tests_by_req:
            _ut_coverage_accordion_html = (
                "<!-- Unit Test Coverage Breakdown -->"
                "<div class=\"aspice-req-item\" onclick=\"toggleAspiceSection('test-coverage')\">"
                "<div class=\"aspice-req-header\"><div style=\"flex: 1;\">"
                "<div class=\"aspice-req-title\">Unit Test Coverage <span class=\"expand-icon\" id=\"icon-test-coverage\">&#9654;</span></div>"
                f"<div class=\"aspice-req-desc\">{len(_tests_by_req)} covered / {len(requirements) - len(_tests_by_req)} missing</div>"
                f"<div style=\"margin-top: 10px;\"><span class=\"stat-value\" style=\"color: #27ae60;\">{_ut_coverage_pct}%</span></div>"
                "</div></div>"
                "<div class=\"aspice-links-detail\" id=\"links-test-coverage\">"
                "<table>"
                "<tr>"
                "<th>Requirement</th>"
                "<th style=\"text-align:center; width:80px;\">Unit Tests</th>"
                "<th style=\"text-align:center; width:80px;\">Passed</th>"
                "<th style=\"text-align:center; width:90px;\">Failed (Bug)</th>"
                "<th style=\"text-align:center; width:100px;\">Excl. (Test Error)</th>"
                "</tr>"
                + _ut_coverage_rows_html +
                "</table>"
                "<p style=\"margin-top:10px; font-size:11px; color:#888;\">"
                "Excl. = Failed (Test Error). Bug = source code did not satisfy the contract."
                "</p>"
                "</div>"
                "</div>"
            )
        else:
            _ut_coverage_accordion_html = ""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Traceability Report</title>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}

        body {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            line-height: 1.6;
        }}

        .container {{
            max-width: 1600px;
            margin: 0 auto;
            background-color: #ffffff;
            padding: 50px;
            border-radius: 20px;
            box-shadow: 0 25px 80px rgba(0,0,0,0.35);
        }}

        header {{
            text-align: center;
            margin-bottom: 50px;
            padding-bottom: 30px;
            border-bottom: 3px solid #e0e0e0;
        }}

        h1 {{
            color: #1a1a2e;
            font-size: 2.8em;
            font-weight: 800;
            margin-bottom: 15px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }}

        .subtitle {{ color: #666; font-size: 1.2em; font-weight: 400; }}

        h2 {{
            color: #2c3e50;
            margin-top: 50px;
            margin-bottom: 25px;
            border-left: 6px solid #667eea;
            padding-left: 25px;
            font-size: 1.8em;
            font-weight: 700;
        }}

        .metadata-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 20px;
            background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
            padding: 30px;
            border-radius: 15px;
            margin-bottom: 40px;
        }}

        .metadata-item {{
            padding: 15px;
            background: white;
            border-radius: 10px;
        }}

        .metadata-item strong {{
            color: #667eea;
            display: block;
            margin-bottom: 8px;
            font-size: 0.9em;
            text-transform: uppercase;
        }}

        .metadata-item span {{ color: #2c3e50; font-size: 1.1em; font-weight: 500; }}

        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 25px;
            margin: 30px 0;
        }}

        .summary-card {{
            padding: 30px;
            border-radius: 15px;
            text-align: center;
            transition: all 0.3s ease;
            box-shadow: 0 8px 25px rgba(0,0,0,0.12);
        }}

        .summary-card:hover {{ transform: translateY(-8px); box-shadow: 0 15px 35px rgba(0,0,0,0.2); }}
        .summary-card.pass {{ background: linear-gradient(135deg, #d4edda 0%, #a8e6cf 100%); border-top: 6px solid #28a745; }}
        .summary-card.fail {{ background: linear-gradient(135deg, #f8d7da 0%, #ff6b6b 100%); border-top: 6px solid #dc3545; }}
        .summary-card.info {{ background: linear-gradient(135deg, #d1ecf1 0%, #6bcfef 100%); border-top: 6px solid #17a2b8; }}
        .summary-card.warning {{ background: linear-gradient(135deg, #fff3cd 0%, #ffd93d 100%); border-top: 6px solid #ffc107; }}
        .summary-card.llm {{ background: linear-gradient(135deg, #e8daef 0%, #d2b4de 100%); border-top: 6px solid #9b59b6; }}

        .summary-card h3 {{ margin: 0 0 15px 0; color: #2c3e50; font-size: 1.1em; font-weight: 600; text-transform: uppercase; }}
        .summary-card .value {{ font-size: 48px; font-weight: 900; margin: 10px 0; color: #1a1a2e; }}
        .summary-card .label {{ font-size: 0.9em; color: #555; font-weight: 500; }}

        .progress-container {{
            width: 100%;
            background-color: #e0e0e0;
            border-radius: 25px;
            height: 30px;
            overflow: hidden;
            margin: 15px 0;
        }}

        .progress-bar {{
            height: 100%;
            border-radius: 25px;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: 700;
            font-size: 0.9em;
            transition: width 0.8s ease;
        }}

        .progress-bar.high {{ background: linear-gradient(90deg, #28a745 0%, #20c997 100%); }}
        .progress-bar.medium {{ background: linear-gradient(90deg, #ffc107 0%, #ff9800 100%); }}
        .progress-bar.low {{ background: linear-gradient(90deg, #dc3545 0%, #c82333 100%); }}

        /* Sticky Header */
        .sticky-header {{
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 1rem 2rem;
            box-shadow: 0 4px 15px rgba(0,0,0,0.3);
            z-index: 1000;
            display: none;
            align-items: center;
            justify-content: space-between;
        }}

        .sticky-header.visible {{ display: flex; }}
        .sticky-header-content {{ display: flex; align-items: center; gap: 30px; }}
        .sticky-title {{ font-size: 1.1em; font-weight: 700; }}
        .sticky-status {{ padding: 8px 20px; border-radius: 20px; font-weight: 700; font-size: 0.9em; }}
        .sticky-status.pass {{ background: #28a745; }}
        .sticky-status.fail {{ background: #dc3545; }}

        /* Export Button */
        .export-buttons {{
            position: fixed;
            top: 1.25rem;
            right: 1.25rem;
            display: flex;
            gap: 0.625rem;
            z-index: 1001;
        }}

        .export-btn {{
            padding: 0.75rem 1.5rem;
            border-radius: 1.5rem;
            border: none;
            font-weight: 700;
            cursor: pointer;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(0,0,0,0.2);
            font-size: 0.9em;
        }}

        .export-btn.print {{ background: linear-gradient(135deg, #28a745 0%, #20c997 100%); color: white; }}
        .export-btn:hover {{ transform: translateY(-3px); box-shadow: 0 6px 20px rgba(0,0,0,0.3); }}

        /* Back to Top Button */
        .back-to-top {{
            position: fixed;
            bottom: 30px;
            right: 30px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            width: 55px;
            height: 55px;
            border-radius: 50%;
            display: none;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            box-shadow: 0 6px 20px rgba(102, 126, 234, 0.4);
            z-index: 999;
            font-size: 24px;
            border: none;
        }}

        .back-to-top.visible {{ display: flex; }}
        .back-to-top:hover {{ transform: translateY(-5px); }}

        /* Expandable Sections */
        .aspice-req-item {{
            background: white;
            border-left: 5px solid #667eea;
            padding: 20px;
            margin: 15px 0;
            border-radius: 10px;
            box-shadow: 0 3px 10px rgba(0,0,0,0.08);
            transition: all 0.3s ease;
            cursor: pointer;
        }}

        .aspice-req-item:hover {{ box-shadow: 0 6px 20px rgba(0,0,0,0.15); transform: translateX(5px); }}
        .aspice-req-item.expanded {{ background: linear-gradient(135deg, #f0f4ff 0%, #e8f0fe 100%); border-left-color: #4a5cd6; }}

        .aspice-req-header {{ display: flex; align-items: center; justify-content: space-between; }}
        .aspice-req-title {{ font-weight: 700; color: #2c3e50; font-size: 1.1em; }}
        .aspice-req-desc {{ color: #666; font-size: 0.95em; margin: 8px 0; }}
        .stat-value {{ font-size: 28px; font-weight: 800; color: #667eea; }}

        .expand-icon {{ font-size: 1.2em; color: #667eea; transition: transform 0.3s ease; }}
        .expand-icon.expanded {{ transform: rotate(90deg); }}

        .aspice-links-detail {{ display: none; margin-top: 20px; padding-top: 20px; border-top: 2px solid #e8f4f8; }}
        .aspice-links-detail.visible {{ display: block; }}

        /* Tables */
        table {{
            width: 100%;
            border-collapse: separate;
            border-spacing: 0;
            margin-top: 15px;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}

        th {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 16px;
            text-align: left;
            font-weight: 700;
            text-transform: uppercase;
            font-size: 0.9em;
        }}

        td {{ padding: 14px; border-bottom: 1px solid #e0e0e0; background-color: #ffffff; }}
        tr:nth-child(even) td {{ background-color: #f8f9fa; }}
        tr:hover td {{ background-color: #e8f4f8; }}

        .badge {{ padding: 6px 14px; border-radius: 20px; color: white; font-size: 0.85em; font-weight: 700; text-transform: uppercase; display: inline-block; }}
        .badge-pass, .badge-confirmed {{ background: linear-gradient(135deg, #28a745 0%, #20c997 100%); }}
        .badge-fail {{ background: linear-gradient(135deg, #dc3545 0%, #c82333 100%); }}
        .badge-det-only {{ background: linear-gradient(135deg, #17a2b8 0%, #138496 100%); }}
        .badge-llm {{ background: linear-gradient(135deg, #9b59b6 0%, #8e44ad 100%); }}

        .link-type {{ padding: 6px 14px; border-radius: 15px; font-size: 0.8em; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; font-weight: 700; display: inline-block; }}

        .confidence-bar {{ width: 80px; height: 20px; background: #ecf0f1; border-radius: 10px; overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 8px; }}
        .confidence-fill {{ height: 100%; background: linear-gradient(90deg, #f39c12 0%, #27ae60 100%); }}

        /* Search */
        .search-container {{ background: white; padding: 20px; border-radius: 12px; margin: 30px 0; box-shadow: 0 4px 15px rgba(0,0,0,0.1); }}
        .search-box {{ width: 100%; padding: 15px 20px; font-size: 1em; border: 2px solid #e0e0e0; border-radius: 25px; outline: none; }}
        .search-box:focus {{ border-color: #667eea; box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1); }}
        .search-results-info {{ margin-top: 10px; color: #666; font-size: 0.9em; }}

        /* Validation Section */
        .validation-section {{
            background: linear-gradient(135deg, #d4edda 0%, #c3e6cb 100%);
            border-left: 6px solid #28a745;
            padding: 30px;
            margin-top: 40px;
            border-radius: 12px;
        }}

        .validation-section h3 {{ color: #155724; margin-bottom: 20px; }}
        .validation-section ul {{ margin: 15px 0; padding-left: 25px; }}
        .validation-section li {{ margin: 10px 0; color: #155724; }}

        footer {{ margin-top: 60px; padding-top: 30px; border-top: 2px solid #e0e0e0; text-align: center; color: #7f8c8d; }}

        @media print {{
            body {{ background: white !important; }}
            .container {{ box-shadow: none !important; }}
            .sticky-header, .back-to-top, .export-buttons {{ display: none !important; }}
        }}
    </style>
</head>
<body>
    <!-- Sticky Header -->
    <div class="sticky-header" id="stickyHeader">
        <div class="sticky-header-content">
            <span class="sticky-title">Traceability Report</span>
            <span class="sticky-status {'pass' if compliance_pct >= 80 else 'warning'}">{compliance_pct}% Coverage</span>
        </div>
    </div>

    <!-- Export Button -->
    <div class="export-buttons">
        <button class="export-btn print" onclick="exportToPDF()" title="Export Report as PDF">📄 Export PDF</button>
        {_verification_btn_html}
    </div>

    <!-- Back to Top Button -->
    <button class="back-to-top" id="backToTop" onclick="scrollToTop()" title="Back to Top">↑</button>

    <div class="container">
        <header id="summary">
            <h1>Traceability Report</h1>
            <p class="subtitle">Bidirectional Traceability Analysis</p>
        </header>

        <div class="metadata-grid">
            <div class="metadata-item">
                <strong>Generated</strong>
                <span>{timestamp}</span>
            </div>
            <div class="metadata-item">
                <strong>Layers</strong>
                <span>Requirements &middot; Architecture &middot; Design &middot; Code{"&middot; Unit Tests" if _tests_by_req else ""}</span>
            </div>
        </div>

        <h2>Executive Summary</h2>
        <div class="summary-cards">
            <div class="summary-card info">
                <h3>Traceability Links</h3>
                <div class="value">{total_links}</div>
            </div>
            <div class="summary-card {'fail' if (len(missing_code_list) + len(missing_design_list) + len(missing_req_list) + len(missing_arch_list)) > 0 else 'pass'}">
                <h3>Untracked Artifacts</h3>
                <div class="value">{len(missing_code_list) + len(missing_design_list) + len(missing_req_list) + len(missing_arch_list)}</div>
            </div>
            <div class="summary-card {'pass' if compliance_pct >= 80 else 'warning'}">
                <h3>Traceability Assessment Coverage</h3>
                <div class="value">{compliance_pct}%</div>
            </div>
        </div>

        <h2 id="bidirectional">Bidirectional Traceability Coverage</h2>
        <p style="color: #555; margin-bottom: 25px;">Unique bidirectional link pairs established between artifacts:</p>

        <div class="aspice-requirements">
            <!-- Requirements ↔ Architecture -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('req-arch')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Requirements ↔ Architecture <span class="expand-icon" id="icon-req-arch">▶</span></div>
                        <div class="aspice-req-desc">Bidirectional traceability between requirements and architecture blocks</div>
                        <div style="margin-top: 10px;"><span class="stat-value">{len(req_to_arch_links)} links</span></div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-req-arch">
                    <table>
                        <tr><th>Requirement</th><th style="text-align: center; width: 60px;">↔</th><th>Architecture Block</th></tr>
                        {''.join(f"<tr><td><strong>{link.get('source_id', '') or link.get('source_name', '')}</strong><br/><small style='color: #999;'>{link.get('source_name', '')}</small></td><td style='text-align: center; color: #667eea; font-weight: bold; font-size: 1.2em;'>↔</td><td><strong>{link.get('target_name', '')}</strong><br/><small style='color: #999;'>Architecture Block</small></td></tr>" for link in req_to_arch_links[:50])}
                    </table>
                    {f"<p style='margin-top: 15px; color: #666;'><em>Showing first 50 of {len(req_to_arch_links)} links</em></p>" if len(req_to_arch_links) > 50 else ''}
                </div>
            </div>

            <!-- Architecture ↔ Design -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('arch-design')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Architecture ↔ Detailed Design <span class="expand-icon" id="icon-arch-design">▶</span></div>
                        <div class="aspice-req-desc">Bidirectional traceability between architecture blocks and detailed design elements</div>
                        <div style="margin-top: 10px;"><span class="stat-value">{len(arch_to_design_links)} links</span></div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-arch-design">
                    <table>
                        <tr><th>Architecture Block</th><th style="text-align: center; width: 60px;">↔</th><th>Design Element</th></tr>
                        {''.join(f"<tr><td><strong>{link.get('source_name', '')}</strong><br/><small style='color: #999;'>Architecture Block</small></td><td style='text-align: center; color: #667eea; font-weight: bold; font-size: 1.2em;'>↔</td><td><strong>{link.get('target_name', '')}</strong><br/><small style='color: #999;'>{link.get('target_type', '').replace('_', ' ').title()}</small></td></tr>" for link in arch_to_design_links[:50])}
                    </table>
                    {f"<p style='margin-top: 15px; color: #666;'><em>Showing first 50 of {len(arch_to_design_links)} links</em></p>" if len(arch_to_design_links) > 50 else ''}
                </div>
            </div>

            <!-- Design ↔ Code -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('design-code')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Detailed Design ↔ Source Code <span class="expand-icon" id="icon-design-code">▶</span></div>
                        <div class="aspice-req-desc">Bidirectional traceability between detailed design elements and source code</div>
                        <div style="margin-top: 10px;"><span class="stat-value">{len(design_to_code_links)} links</span></div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-design-code">
                    <table>
                        <tr><th>Design Element</th><th style="text-align: center; width: 60px;">↔</th><th>Source Code</th></tr>
                        {_design_code_table_html}
                    </table>
                    {f"<p style='margin-top: 15px; color: #666;'><em>Showing first 50 of {len(design_to_code_links)} links</em></p>" if len(design_to_code_links) > 50 else ''}
                    {f"<p style='margin-top: 10px; font-size: 0.85em; color: #666; background: #fffbec; border-left: 3px solid #f39c12; padding: 8px 12px;'><em><strong>Note:</strong> The <code>process</code> function appears {sum(1 for l in design_to_code_links if l.get('target_name') == 'process')} times because it is a polymorphic dispatcher that implements all arithmetic operation sequences (Addition, Subtraction, Multiplication, Division). These are distinct design interactions mapped to a single shared implementation — not duplicates.</em></p>" if sum(1 for l in design_to_code_links if l.get('target_name') == 'process') > 1 else ''}
                </div>
            </div>

            <!-- Requirements ↔ Design -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('req-design')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Requirements ↔ Detailed Design <span class="expand-icon" id="icon-req-design">▶</span></div>
                        <div class="aspice-req-desc">Bidirectional traceability between detailed design elements and requirements</div>
                        <div style="margin-top: 10px;"><span class="stat-value">{len(req_to_design_links)} links</span></div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-req-design">
                    <table>
                        <tr><th>Requirement</th><th style="text-align: center; width: 60px;">↔</th><th>Design Element</th></tr>
                        {''.join(f"<tr><td><strong>{link.get('source_id', '') or link.get('source_name', '')}</strong><br/><small style='color: #999;'>{link.get('source_name', '')}</small></td><td style='text-align: center; color: #667eea; font-weight: bold; font-size: 1.2em;'>↔</td><td><strong>{link.get('target_name', '')}</strong><br/><small style='color: #999;'>{link.get('target_type', '').replace('_', ' ').title()}</small></td></tr>" for link in req_to_design_links[:50])}
                    </table>
                    {f"<p style='margin-top: 15px; color: #666;'><em>Showing first 50 of {len(req_to_design_links)} links</em></p>" if len(req_to_design_links) > 50 else ''}
                </div>
            </div>

            <!-- Requirements ↔ Code -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('req-code')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Source Code ↔ Requirements <span class="expand-icon" id="icon-req-code">▶</span></div>
                        <div class="aspice-req-desc">Bidirectional traceability between source code and requirements</div>
                        <div style="margin-top: 10px;"><span class="stat-value">{len(req_to_code_links)} links</span></div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-req-code">
                    <table>
                        <tr><th>Source Code</th><th style="text-align: center; width: 60px;">↔</th><th>Requirement</th></tr>
                        {''.join(f"<tr><td><strong>{link.get('target_name', '')}</strong><br/><small style='color: #999;'>{link.get('target_type', '').title()}</small></td><td style='text-align: center; color: #667eea; font-weight: bold; font-size: 1.2em;'>↔</td><td><strong>{link.get('source_id', '') or link.get('source_name', '')}</strong><br/><small style='color: #999;'>{link.get('source_name', '')}</small></td></tr>" for link in req_to_code_links[:50])}
                    </table>
                    {f"<p style='margin-top: 15px; color: #666;'><em>Showing first 50 of {len(req_to_code_links)} links</em></p>" if len(req_to_code_links) > 50 else ''}
                </div>
            </div>

            {_sc_ut_accordion_html}

            {_req_ut_accordion_html}
        </div>

        <h2 id="matrix">Full Traceability Matrix</h2>

        <div class="search-container">
            <input type="text" id="searchBox" class="search-box" placeholder="Search traceability links (requirement ID, architecture block, design element, code...)">
            <div class="search-results-info" id="searchResultsInfo"></div>
        </div>

        <table id="traceabilityTable">
            <thead>
                <tr>
                    <th>Source Type</th>
                    <th>Source</th>
                    <th>Link Type</th>
                    <th>Target Type</th>
                    <th>Target</th>
                </tr>
            </thead>
            <tbody id="traceabilityTableBody">
                {''.join(f"<tr class='trace-row' data-index='{idx}' data-link-type='{link.get('link_type', '')}'><td><strong>{link.get('source_type', '').replace('_', ' ').title()}</strong></td><td>{('<strong>' + link.get('source_id','') + '</strong><br/><small style=' + chr(39) + 'color:#999;' + chr(39) + '>' + link.get('source_name','') + '</small>') if ('requirement' in link.get('source_type','') and link.get('source_id') and link.get('source_name') and link.get('source_id') != link.get('source_name')) else (link.get('source_name','') or link.get('source_id',''))}</td><td><span class='link-type'>{link.get('link_type', '').replace('_', ' → ').replace('requirement', 'Req').replace('architecture', 'Arch').replace('design', 'Design').replace('code', 'Code')}</span></td><td><strong>{link.get('target_type', '').replace('_', ' ').title()}</strong></td><td>{link.get('target_name', '')}</td></tr>" for idx, link in enumerate(all_vmodel_links))}
            </tbody>
        </table>

        {f"<div id='paginationControls' style='display: flex; justify-content: center; align-items: center; margin: 25px 0; gap: 15px;'><button id='showMoreBtn' onclick='showMoreLinks()' style='background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border: none; padding: 12px 30px; border-radius: 25px; font-size: 1em; font-weight: 600; cursor: pointer;'>📄 Show More Links</button><span id='paginationInfo' style='color: #666;'>Showing <span id='visibleCount'>50</span> of {len(all_vmodel_links)}</span></div>" if len(all_vmodel_links) > 50 else ''}

        <h2 id="coverage-breakdown">Coverage Breakdown</h2>
        <div class="aspice-requirements">
            <!-- Requirements Coverage Breakdown -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('req-coverage')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Requirements Coverage <span class="expand-icon" id="icon-req-coverage">▶</span></div>
                        <div class="aspice-req-desc">{covered_reqs} covered / {total_reqs - covered_reqs} missing</div>
                        <div style="margin-top: 10px;">
                            <span class="stat-value" style="color: #28a745;">{req_coverage_pct}%</span>
                        </div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-req-coverage">
                    <h4 style="color: #28a745; margin-bottom: 10px;">Covered Requirements ({covered_reqs})</h4>
                    <div style="max-height: 200px; overflow-y: auto; margin-bottom: 15px;">
                        {''.join(f"<div style='padding: 8px; background: #f8fff8; border-left: 3px solid #28a745; margin-bottom: 5px;'><strong>{r.get('id', '')}</strong>: {r.get('name', '') or r.get('text', '')[:80]}</div>" for r in covered_req_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(covered_req_list) - 30} more</div>" if len(covered_req_list) > 30 else ''}
                    </div>
                    <h4 style="color: #dc3545; margin-bottom: 10px;">Missing Requirements ({total_reqs - covered_reqs})</h4>
                    <div style="max-height: 200px; overflow-y: auto;">
                        {''.join(f"<div style='padding: 8px; background: #fff8f8; border-left: 3px solid #dc3545; margin-bottom: 5px;'><strong>{r.get('id', '')}</strong>: {r.get('name', '') or r.get('text', '')[:80]}</div>" for r in missing_req_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(missing_req_list) - 30} more</div>" if len(missing_req_list) > 30 else ''}
                    </div>
                </div>
            </div>

            <!-- Architecture Block Coverage Breakdown -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('arch-coverage')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Architecture Block Coverage <span class="expand-icon" id="icon-arch-coverage">▶</span></div>
                        <div class="aspice-req-desc">{covered_arch} covered / {total_arch - covered_arch} missing</div>
                        <div style="margin-top: 10px;">
                            <span class="stat-value" style="color: #28a745;">{arch_coverage_pct}%</span>
                        </div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-arch-coverage">
                    <h4 style="color: #28a745; margin-bottom: 10px;">Covered Architecture Blocks ({covered_arch})</h4>
                    <div style="max-height: 200px; overflow-y: auto; margin-bottom: 15px;">
                        {''.join(f"<div style='padding: 8px; background: #f8fff8; border-left: 3px solid #28a745; margin-bottom: 5px;'><strong>{a.get('id', '')}</strong>: {a.get('name', '')}</div>" for a in covered_arch_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(covered_arch_list) - 30} more</div>" if len(covered_arch_list) > 30 else ''}
                    </div>
                    <h4 style="color: #dc3545; margin-bottom: 10px;">Missing Architecture Blocks ({total_arch - covered_arch})</h4>
                    <div style="max-height: 200px; overflow-y: auto;">
                        {''.join(f"<div style='padding: 8px; background: #fff8f8; border-left: 3px solid #dc3545; margin-bottom: 5px;'><strong>{a.get('id', '')}</strong>: {a.get('name', '')}</div>" for a in missing_arch_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(missing_arch_list) - 30} more</div>" if len(missing_arch_list) > 30 else ''}
                    </div>
                </div>
            </div>

            <!-- Design Element Coverage Breakdown -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('design-coverage')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Design Element Coverage <span class="expand-icon" id="icon-design-coverage">▶</span></div>
                        <div class="aspice-req-desc">{covered_design} covered / {total_design - covered_design} missing</div>
                        <div style="margin-top: 10px;">
                            <span class="stat-value" style="color: #28a745;">{design_coverage_pct}%</span>
                        </div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-design-coverage">
                    <h4 style="color: #28a745; margin-bottom: 10px;">Covered Design Elements ({covered_design})</h4>
                    <div style="max-height: 200px; overflow-y: auto; margin-bottom: 15px;">
                        {''.join(f"<div style='padding: 8px; background: #f8fff8; border-left: 3px solid #28a745; margin-bottom: 5px;'><strong>{d.get('type', '').title()}</strong>: {d.get('name', '')}</div>" for d in covered_design_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(covered_design_list) - 30} more</div>" if len(covered_design_list) > 30 else ''}
                    </div>
                    <h4 style="color: #dc3545; margin-bottom: 10px;">Missing Design Elements ({total_design - covered_design})</h4>
                    <div style="max-height: 200px; overflow-y: auto;">
                        {''.join(f"<div style='padding: 8px; background: #fff8f8; border-left: 3px solid #dc3545; margin-bottom: 5px;'><strong>{d.get('type', '').title()}</strong>: {d.get('name', '')}</div>" for d in missing_design_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(missing_design_list) - 30} more</div>" if len(missing_design_list) > 30 else ''}
                    </div>
                </div>
            </div>

            <!-- Code Element Coverage Breakdown -->
            <div class="aspice-req-item" onclick="toggleAspiceSection('code-coverage')">
                <div class="aspice-req-header">
                    <div style="flex: 1;">
                        <div class="aspice-req-title">Code Element Coverage <span class="expand-icon" id="icon-code-coverage">▶</span></div>
                        <div class="aspice-req-desc">{covered_code} covered / {len(missing_code_list)} missing</div>
                        <div style="margin-top: 10px;">
                            <span class="stat-value" style="color: #28a745;">{code_coverage_pct}%</span>
                        </div>
                    </div>
                </div>
                <div class="aspice-links-detail" id="links-code-coverage">
                    <h4 style="color: #28a745; margin-bottom: 10px;">Covered Code Elements ({covered_code})</h4>
                    <div style="max-height: 200px; overflow-y: auto; margin-bottom: 15px;">
                        {''.join(f"<div style='padding: 8px; background: #f8fff8; border-left: 3px solid #28a745; margin-bottom: 5px;'><strong>{c.get('type', '').title()}</strong>: {c.get('name', '')} <small style='color: #666;'>({c.get('file', '')})</small></div>" for c in covered_code_list[:30])}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(covered_code_list) - 30} more</div>" if len(covered_code_list) > 30 else ''}
                    </div>
                    <h4 style="color: #dc3545; margin-bottom: 10px;">Missing Code Elements ({len(missing_code_list)})</h4>
                    <div style="max-height: 200px; overflow-y: auto;">
                        {''.join(f"<div style='padding: 8px; background: #fff8f8; border-left: 3px solid #dc3545; margin-bottom: 5px;'><strong>{c.get('type', '').title()}</strong>: {c.get('name', '')} <small style='color: #666;'>({c.get('file', '')})</small></div>" for c in missing_code_list[:30]) if missing_code_list else "<div style='color: #28a745; padding: 10px;'>All code elements are traced!</div>"}
                        {f"<div style='color: #666; font-style: italic;'>...and {len(missing_code_list) - 30} more</div>" if len(missing_code_list) > 30 else ''}
                    </div>
                </div>
            </div>

            {_ut_coverage_accordion_html}
        </div>

        {_build_gap_analysis_html(gap_diagnoses) if gap_diagnoses else ""}

        <div class="validation-section">
            <h3>Traceability Health Summary</h3>
            <ul>
                <li><strong>Bidirectional Links:</strong> {total_links} links established across Requirements ↔ Architecture ↔ Design ↔ Code{"↔ Unit Tests" if unit_test_results else ""}</li>
                <li><strong>Layer Coverage:</strong> See Coverage Breakdown above for per-layer artifact coverage detail</li>
                {f"<li style='color: #dc3545;'><strong>Untracked Artifacts ({len(gap_diagnoses)}):</strong> See Open Gap Analysis section above for root cause details and recommended actions.</li>" if gap_diagnoses else "<li style='color: #28a745;'><strong>Untracked Artifacts:</strong> None — all artifacts have complete trace chains</li>"}
            </ul>
            <p style="margin-top: 20px;"><strong>Overall Traceability Coverage:</strong> <span class="badge badge-confirmed">{compliance_pct}%</span></p>
            <p><strong>Review Status:</strong> Ready for Engineering Approval</p>
        </div>

        <footer>
            <p>Generated by UC3 Engineering Agent System</p>
            <p>Traceability Report | {timestamp}</p>
        </footer>
    </div>

    <script>
        // Toggle Section
        function toggleAspiceSection(sectionId) {{
            const linksDiv = document.getElementById('links-' + sectionId);
            const icon = document.getElementById('icon-' + sectionId);
            const item = linksDiv ? linksDiv.closest('.aspice-req-item') : null;

            if (linksDiv && linksDiv.classList.contains('visible')) {{
                linksDiv.classList.remove('visible');
                if (icon) icon.classList.remove('expanded');
                if (item) item.classList.remove('expanded');
            }} else if (linksDiv) {{
                linksDiv.classList.add('visible');
                if (icon) icon.classList.add('expanded');
                if (item) item.classList.add('expanded');
            }}
        }}

        // Sticky Header and Back to Top
        window.addEventListener('scroll', function() {{
            const stickyHeader = document.getElementById('stickyHeader');
            const backToTop = document.getElementById('backToTop');

            if (window.scrollY > 200) {{
                if (stickyHeader) stickyHeader.classList.add('visible');
                if (backToTop) backToTop.classList.add('visible');
            }} else {{
                if (stickyHeader) stickyHeader.classList.remove('visible');
                if (backToTop) backToTop.classList.remove('visible');
            }}
        }});

        function scrollToTop() {{
            window.scrollTo({{ top: 0, behavior: 'smooth' }});
        }}

        // Export to PDF
        function exportToPDF() {{
            const sections = ['req-arch', 'arch-design', 'design-code', 'req-design', 'req-code', 'req-coverage', 'arch-coverage', 'design-coverage', 'code-coverage'];
            sections.forEach(sectionId => {{
                const content = document.getElementById('links-' + sectionId);
                if (content && !content.classList.contains('visible')) {{
                    content.classList.add('visible');
                }}
            }});

            const allTraceRows = document.querySelectorAll('.trace-row');
            allTraceRows.forEach(row => {{ row.style.display = ''; }});

            setTimeout(() => {{ window.print(); }}, 300);
        }}

        // Pagination
        let currentPage = 1;
        const linksPerPage = 50;
        const allRows = document.querySelectorAll('.trace-row');
        const totalLinks = allRows.length;

        function initPagination() {{
            updatePagination();
            updatePaginationInfo();
        }}

        function updatePagination() {{
            const end = currentPage * linksPerPage;
            allRows.forEach((row, index) => {{
                row.style.display = index < end ? '' : 'none';
            }});

            const showMoreBtn = document.getElementById('showMoreBtn');
            if (showMoreBtn) {{
                showMoreBtn.style.display = end >= totalLinks ? 'none' : 'inline-block';
            }}
        }}

        function updatePaginationInfo() {{
            const visibleCountElem = document.getElementById('visibleCount');
            if (visibleCountElem) {{
                visibleCountElem.textContent = Math.min(currentPage * linksPerPage, totalLinks);
            }}
        }}

        function showMoreLinks() {{
            currentPage++;
            updatePagination();
            updatePaginationInfo();
        }}

        if (allRows.length > 0) {{ initPagination(); }}

        // Search
        const searchBox = document.getElementById('searchBox');
        const traceabilityTable = document.getElementById('traceabilityTable');
        const searchResultsInfo = document.getElementById('searchResultsInfo');

        if (searchBox && traceabilityTable) {{
            searchBox.addEventListener('input', function() {{
                const searchTerm = this.value.toLowerCase().trim();
                const rows = traceabilityTable.getElementsByTagName('tr');
                let visibleCount = 0;
                let totalRows = 0;

                for (let i = 1; i < rows.length; i++) {{
                    const row = rows[i];
                    const text = row.textContent.toLowerCase();
                    totalRows++;

                    if (searchTerm === '' || text.includes(searchTerm)) {{
                        row.style.display = '';
                        visibleCount++;
                    }} else {{
                        row.style.display = 'none';
                    }}
                }}

                if (searchTerm !== '') {{
                    if (searchResultsInfo) {{
                        searchResultsInfo.textContent = 'Showing ' + visibleCount + ' of ' + totalRows + ' links';
                        searchResultsInfo.style.color = visibleCount === 0 ? '#dc3545' : '#28a745';
                    }}
                    const paginationControls = document.getElementById('paginationControls');
                    if (paginationControls) paginationControls.style.display = 'none';
                }} else {{
                    if (searchResultsInfo) searchResultsInfo.textContent = '';
                    currentPage = 1;
                    updatePagination();
                    updatePaginationInfo();
                    const paginationControls = document.getElementById('paginationControls');
                    if (paginationControls) paginationControls.style.display = 'flex';
                }}
            }});
        }}

        // Animate progress bars on load
        window.addEventListener('load', function() {{
            const progressBars = document.querySelectorAll('.progress-bar');
            progressBars.forEach(bar => {{
                const width = bar.style.width;
                bar.style.width = '0%';
                setTimeout(() => {{ bar.style.width = width; }}, 100);
            }});
        }});

        // Details toggle — flip chevron text on expand/collapse
        document.querySelectorAll('details').forEach(function(d) {{
            d.addEventListener('toggle', function() {{
                var span = d.querySelector('summary .section-toggle');
                if (span) {{
                    span.innerHTML = d.open ? 'Click to collapse &#9650;' : 'Click to expand &#9660;';
                }}
            }});
        }});
    </script>
</body>
</html>
"""


        output_path = _normalize_path(output_path)
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html)

        print(f"   [OK] Final report saved: {output_file.absolute()}", flush=True, file=sys.stderr)

        return _ensure_dict_return({
            "status": "success",
            "report_path": str(output_file.absolute()),
            "timestamp": timestamp,
            "total_links": total_links,
            "requirements_covered": covered_reqs,
            "total_requirements": total_reqs,
            "user_message": f"Final report generated: {output_file.absolute()}"
        }, "generate_final_rectified_report")

    except Exception as e:
        error_msg = f"Failed to generate final report: {str(e)}"
        print(f"   [ERROR] {error_msg}", flush=True, file=sys.stderr)
        import traceback
        traceback.print_exc()
        return _ensure_dict_return({"error": error_msg}, "generate_final_rectified_report")


if __name__ == "__main__":
    mcp.run()
