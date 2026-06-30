"""Document management: upload, parse, store, search and Q&A with optional vector embeddings."""

from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any


class DocumentManager:
    """Manages uploaded documents: parsing, storage, search and Q&A.

    When a model_client is provided, uses vector embeddings (RAG) for
    semantic search. Falls back to keyword search otherwise.
    """

    EMBEDDING_BATCH_SIZE = 20  # Max texts per embedding API call

    def __init__(self, data_root: str | Path, model_client=None):
        self.root = Path(data_root) / "documents"
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "files").mkdir(exist_ok=True)
        self.meta_path = self.root / "index.json"
        self._index = self._load_index()
        self.model_client = model_client
        self._embedding_available = None  # Lazy-check: None=unknown, True/False

    # ---- Index persistence ----

    def _load_index(self) -> dict:
        if self.meta_path.exists():
            try:
                return json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"documents": []}

    def _save_index(self):
        self.meta_path.write_text(
            json.dumps(self._index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ---- Upload & Parse ----

    def save_upload(self, filename: str, content: bytes) -> dict:
        """Save an uploaded file and parse its text content."""
        doc_id = uuid.uuid4().hex[:10]
        ext = Path(filename).suffix.lower()
        safe_name = f"{doc_id}{ext}"
        file_path = self.root / "files" / safe_name
        file_path.write_bytes(content)

        # Parse text content
        text = ""
        parse_error = None
        try:
            text = self._extract_text(file_path, ext)
        except Exception as e:
            parse_error = str(e)[:200]

        # Chunk the text for search
        chunks = self._chunk_text(text) if text else []

        # Compute embeddings for chunks if model_client is available
        has_embeddings = False
        if chunks and self._embeddings_enabled():
            try:
                embeddings = self._compute_embeddings_batched(
                    [c["text"] for c in chunks]
                )
                for chunk, emb in zip(chunks, embeddings):
                    chunk["embedding"] = emb
                has_embeddings = True
            except Exception as e:
                # Embeddings failed — continue without them
                import logging
                logging.getLogger("doc-manager").warning(
                    "Embedding failed for %s: %s", filename, e
                )

        doc = {
            "id": doc_id,
            "filename": filename,
            "ext": ext,
            "size": len(content),
            "file_path": str(file_path),
            "uploaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "status": "parsed" if text else ("error" if parse_error else "empty"),
            "parse_error": parse_error,
            "text_preview": text[:500] if text else "",
            "char_count": len(text),
            "chunk_count": len(chunks),
            "has_embeddings": has_embeddings,
            "chunks": chunks,  # list of {text, start, end, embedding?}
        }
        self._index["documents"].append(doc)
        self._save_index()
        return self._public_doc(doc)

    def _extract_text(self, file_path: Path, ext: str) -> str:
        """Extract text content from a file."""
        if ext == ".txt" or ext == ".md" or ext == ".csv":
            return file_path.read_text(encoding="utf-8", errors="replace")

        if ext == ".json":
            data = json.loads(file_path.read_text(encoding="utf-8"))
            return json.dumps(data, ensure_ascii=False, indent=2)

        if ext == ".pdf":
            return self._parse_pdf(file_path)

        if ext in (".docx", ".doc"):
            return self._parse_docx(file_path)

        if ext in (".xlsx", ".xls"):
            return self._parse_excel(file_path)

        if ext in (".pptx", ".ppt"):
            return self._parse_pptx(file_path)

        if ext in (".png", ".jpg", ".jpeg", ".bmp", ".tiff"):
            return self._parse_image(file_path)

        # Fallback: try reading as text
        try:
            return file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""

    def _parse_pdf(self, path: Path) -> str:
        """Parse PDF to text with table extraction."""
        # Try pdfplumber first (better table support)
        try:
            import pdfplumber
            text_parts = []
            with pdfplumber.open(path) as pdf:
                for i, page in enumerate(pdf.pages):
                    text_parts.append(f"\n[Page {i + 1}]\n")
                    # Try extracting tables first
                    tables = page.extract_tables()
                    if tables:
                        for table in tables:
                            text_parts.append(self._format_markdown_table(table))
                            text_parts.append("")
                        # Extract text excluding table regions to avoid duplication
                        page_for_text = page
                        for table_bbox in (page.find_tables() or []):
                            page_for_text = page_for_text.crop(
                                (0, 0, page.width, page.height),
                                relative=False,
                            )
                        # Use filtered text (non-table regions only)
                        try:
                            non_table_text = self._extract_non_table_text(page, tables)
                            if non_table_text:
                                text_parts.append(non_table_text)
                        except Exception:
                            # Fallback: include all text (may duplicate tables)
                            page_text = page.extract_text()
                            if page_text:
                                text_parts.append(page_text)
                    else:
                        page_text = page.extract_text()
                        if page_text:
                            text_parts.append(page_text)
                    text_parts.append("")
            return "\n".join(text_parts)
        except ImportError:
            pass
        # Fallback to PyPDF2 (no table support)
        try:
            import PyPDF2
            text_parts = []
            with open(path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
            return "\n\n".join(text_parts)
        except ImportError:
            return "[PDF parsing requires PyPDF2 or pdfplumber: pip install PyPDF2]"

    @staticmethod
    def _extract_non_table_text(page, tables) -> str:
        """Extract text from a PDF page, excluding regions occupied by tables.

        Uses pdfplumber's char-level extraction and filters out characters
        that fall within table bounding boxes.
        """
        # Get table bounding boxes as (x0, top, x1, bottom)
        table_bboxes = []
        for t_obj in (page.find_tables() or []):
            table_bboxes.append(t_obj.bbox)

        if not table_bboxes:
            return page.extract_text() or ""

        # Get all characters on the page
        chars = page.chars
        if not chars:
            return ""

        # Filter out characters inside table bounding boxes
        non_table_chars = []
        for ch in chars:
            cx, cy = ch["x0"], ch["top"]
            in_table = False
            for x0, top, x1, bottom in table_bboxes:
                if x0 - 2 <= cx <= x1 + 2 and top - 2 <= cy <= bottom + 2:
                    in_table = True
                    break
            if not in_table:
                non_table_chars.append(ch)

        if not non_table_chars:
            return ""

        # Reconstruct text from remaining chars, grouping by line
        non_table_chars.sort(key=lambda c: (round(c["top"], 1), c["x0"]))
        lines = []
        current_line = [non_table_chars[0]]
        for ch in non_table_chars[1:]:
            if abs(ch["top"] - current_line[-1]["top"]) < 3:
                current_line.append(ch)
            else:
                lines.append("".join(c["text"] for c in current_line))
                current_line = [ch]
        lines.append("".join(c["text"] for c in current_line))
        return "\n".join(line.strip() for line in lines if line.strip())

    def _parse_docx(self, path: Path) -> str:
        """Parse DOCX to text with markdown table formatting."""
        try:
            from docx import Document
            doc = Document(str(path))
            parts = []
            for element in doc.element.body:
                tag = element.tag.split("}")[-1] if "}" in element.tag else element.tag
                if tag == "p":
                    # Paragraph
                    from docx.text.paragraph import Paragraph
                    para = Paragraph(element, doc)
                    if para.text.strip():
                        parts.append(para.text)
                elif tag == "tbl":
                    # Table — convert to markdown
                    from docx.table import Table as DocxTable
                    table = DocxTable(element, doc)
                    rows = []
                    for row in table.rows:
                        cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                        rows.append(cells)
                    if rows:
                        parts.append(self._format_markdown_table(rows))
            return "\n\n".join(parts)
        except ImportError:
            return "[DOCX parsing requires python-docx: pip install python-docx]"

    def _parse_excel(self, path: Path) -> str:
        """Parse Excel to text with markdown table formatting per sheet."""
        try:
            import openpyxl
            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            text_parts = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                text_parts.append(f"### Sheet: {sheet_name}")
                rows = []
                for row in ws.iter_rows(values_only=True):
                    cells = [str(c) if c is not None else "" for c in row]
                    # Skip completely empty rows
                    if any(c.strip() for c in cells):
                        rows.append(cells)
                if rows:
                    text_parts.append(self._format_markdown_table(rows))
                text_parts.append("")
            wb.close()
            return "\n".join(text_parts)
        except ImportError:
            return "[Excel parsing requires openpyxl: pip install openpyxl]"

    def _parse_pptx(self, path: Path) -> str:
        """Parse PowerPoint to text with table and image detection."""
        try:
            from pptx import Presentation
        except ImportError:
            return "[PPTX parsing requires python-pptx: pip install python-pptx]"

        try:
            prs = Presentation(str(path))
        except Exception as exc:
            return f"[Failed to open PPTX: {exc}]"

        parts = []
        for i, slide in enumerate(prs.slides, 1):
            slide_parts = [f"## Slide {i}"]
            # Try to get slide title
            if slide.shapes.title and slide.shapes.title.has_text_frame:
                title = slide.shapes.title.text_frame.text.strip()
                if title:
                    slide_parts[0] = f"## Slide {i}: {title}"
            for shape in slide.shapes:
                if shape == slide.shapes.title:
                    continue  # Already handled
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        text = para.text.strip()
                        if text:
                            slide_parts.append(text)
                if shape.has_table:
                    rows = []
                    for row in shape.table.rows:
                        rows.append([cell.text.strip() for cell in row.cells])
                    if rows:
                        slide_parts.append(self._format_markdown_table(rows))
                # Detect images
                try:
                    if shape.shape_type == 13:  # MSO_SHAPE_TYPE.PICTURE
                        slide_parts.append(f"[Image: {shape.name}]")
                except Exception:
                    pass
            parts.append("\n".join(slide_parts))
        return "\n\n".join(parts) if parts else "[Empty presentation]"

    def _parse_image(self, path: Path) -> str:
        """Parse image using easyocr for text and table recognition."""
        try:
            import easyocr
        except ImportError:
            return "[Image OCR requires easyocr: pip install easyocr]"

        reader = easyocr.Reader(["ch_sim", "en"], gpu=False)
        results = reader.readtext(str(path))
        if not results:
            return "[No text detected in image]"

        # Try detecting table structure from OCR coordinates
        table_text = self._detect_ocr_table(results)
        if table_text:
            return table_text

        # Fallback: Group results by vertical proximity (same line)
        lines = self._group_ocr_lines(results)
        parts = []
        for line in lines:
            parts.append(" ".join(text for _, text, conf in line))
        return "\n".join(parts)

    @staticmethod
    def _group_ocr_lines(results: list) -> list:
        """Group OCR results by vertical proximity into lines.

        Each OCR result is (bbox, text, confidence).
        Bbox is [[x1,y1],[x2,y2],[x3,y3],[x4,y4]].
        """
        if not results:
            return []

        # Calculate vertical center for each result
        items = []
        for bbox, text, conf in results:
            try:
                y_center = (bbox[0][1] + bbox[2][1]) / 2
                x_center = (bbox[0][0] + bbox[2][0]) / 2
            except (IndexError, TypeError):
                continue  # Skip malformed bbox
            items.append((y_center, x_center, text, conf))

        if not items:
            return []

        # Sort by vertical center, then horizontal
        items.sort(key=lambda i: (i[0], i[1]))

        # Group items that are on the same line (within 15px vertical distance)
        lines = []
        current_line = [items[0]]
        for item in items[1:]:
            if abs(item[0] - current_line[-1][0]) < 15:
                current_line.append(item)
            else:
                # Sort current line by x position and add to lines
                current_line.sort(key=lambda i: i[1])
                lines.append([(i[1], i[2], i[3]) for i in current_line])
                current_line = [item]
        # Don't forget the last line
        current_line.sort(key=lambda i: i[1])
        lines.append([(i[1], i[2], i[3]) for i in current_line])

        return lines

    @staticmethod
    def _detect_ocr_table(results: list) -> str | None:
        """Detect table structure from OCR results using coordinate clustering.

        Analyzes x/y positions to find aligned columns and rows.
        Returns a markdown table string if a table pattern (>=3 cols, >=2 rows)
        is detected, otherwise None.
        """
        if len(results) < 6:
            return None

        # Extract centers and text
        items = []
        for bbox, text, conf in results:
            try:
                y_center = (bbox[0][1] + bbox[2][1]) / 2
                x_center = (bbox[0][0] + bbox[2][0]) / 2
                x_left = bbox[0][0]
                x_right = bbox[2][0]
            except (IndexError, TypeError):
                continue
            items.append({
                "x_center": x_center, "y_center": y_center,
                "x_left": x_left, "x_right": x_right,
                "text": text, "conf": conf,
            })

        if len(items) < 6:
            return None

        # Group into rows by y-proximity
        items.sort(key=lambda i: (i["y_center"], i["x_center"]))
        rows = []
        current_row = [items[0]]
        for item in items[1:]:
            if abs(item["y_center"] - current_row[-1]["y_center"]) < 15:
                current_row.append(item)
            else:
                current_row.sort(key=lambda i: i["x_center"])
                rows.append(current_row)
                current_row = [item]
        current_row.sort(key=lambda i: i["x_center"])
        rows.append(current_row)

        if len(rows) < 2:
            return None

        # Detect columns: cluster x_center values across all rows
        all_x = sorted(set(round(it["x_center"], -1) for row in rows for it in row))
        if len(all_x) < 3:
            return None

        # Check if columns are consistent: each row should have similar count
        col_counts = [len(row) for row in rows]
        if max(col_counts) - min(col_counts) > max(2, len(rows)):
            return None  # Too inconsistent for a table

        # Build table: assign each item to nearest column
        table_rows = []
        for row in rows:
            cells = []
            for item in row:
                cells.append(item["text"])
            table_rows.append(cells)

        # Validate: all rows should have same number of cells (or close)
        target_cols = max(len(r) for r in table_rows)
        if target_cols < 3:
            return None

        # Pad shorter rows
        for r in table_rows:
            while len(r) < target_cols:
                r.append("")

        # Check if at least half the rows have the target column count
        full_rows = sum(1 for r in table_rows if len([c for c in r if c.strip()]) >= target_cols - 1)
        if full_rows < len(table_rows) * 0.5:
            return None

        return DocumentManager._format_markdown_table(table_rows)

    @staticmethod
    def _format_markdown_table(rows: list[list[str]]) -> str:
        """Format a list of rows into a markdown table.

        Args:
            rows: List of lists, where each inner list is a row of cell values.

        Returns:
            A formatted markdown table string.
        """
        if not rows:
            return ""
        # Clean up cells
        cleaned = []
        for row in rows:
            cleaned.append([str(c).replace("\n", " ").strip() for c in row])
        # Determine column count (use max width)
        col_count = max(len(r) for r in cleaned)
        # Pad rows to same length
        for row in cleaned:
            while len(row) < col_count:
                row.append("")
        # Calculate column widths
        widths = [0] * col_count
        for row in cleaned:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        # Cap widths to keep output readable
        widths = [min(w, 40) for w in widths]
        # Build markdown
        lines = []
        # Header row
        header = "| " + " | ".join(cleaned[0][i].ljust(widths[i]) for i in range(col_count)) + " |"
        lines.append(header)
        # Separator
        sep = "| " + " | ".join("-" * widths[i] for i in range(col_count)) + " |"
        lines.append(sep)
        # Data rows
        for row in cleaned[1:]:
            line = "| " + " | ".join(row[i].ljust(widths[i]) for i in range(col_count)) + " |"
            lines.append(line)
        return "\n".join(lines)

    def _chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> list[dict]:
        """Split text into overlapping chunks for search.

        Extracts page numbers from [Page N] markers for evidence citation.
        """
        import re as _re
        # Pre-compute page boundaries from [Page N] markers
        page_breaks = [(m.start(), int(m.group(1))) for m in _re.finditer(r'\[Page (\d+)\]', text)]

        chunks = []
        start = 0
        idx = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            chunk_text = text[start:end].strip()
            if chunk_text:
                # Determine page number for this chunk
                page = None
                for pos, pg in page_breaks:
                    if pos <= start:
                        page = pg
                    else:
                        break
                chunk_data: dict = {
                    "idx": idx,
                    "text": chunk_text,
                    "start": start,
                    "end": end,
                }
                if page is not None:
                    chunk_data["page"] = page
                chunks.append(chunk_data)
                idx += 1
            start = end - overlap if end < len(text) else end
        return chunks

    # ---- Listing ----

    def list_documents(self) -> list[dict]:
        """List all documents (public fields only)."""
        return [self._public_doc(d) for d in self._index["documents"]]

    def get_document(self, doc_id: str) -> dict | None:
        """Get a single document's full info."""
        for d in self._index["documents"]:
            if d["id"] == doc_id:
                return self._public_doc(d, include_chunks=True)
        return None

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document and its file."""
        docs = self._index["documents"]
        for i, d in enumerate(docs):
            if d["id"] == doc_id:
                # Remove file
                try:
                    Path(d["file_path"]).unlink(missing_ok=True)
                except Exception:
                    pass
                docs.pop(i)
                self._save_index()
                return True
        return False

    def _public_doc(self, doc: dict, include_chunks: bool = False) -> dict:
        """Return a document dict safe for API responses."""
        result = {
            "id": doc["id"],
            "filename": doc["filename"],
            "ext": doc["ext"],
            "size": doc["size"],
            "uploaded_at": doc["uploaded_at"],
            "status": doc["status"],
            "parse_error": doc.get("parse_error"),
            "text_preview": doc.get("text_preview", ""),
            "char_count": doc.get("char_count", 0),
            "chunk_count": doc.get("chunk_count", 0),
            "has_embeddings": doc.get("has_embeddings", False),
        }
        if include_chunks:
            # Strip embeddings from chunk data in API responses (too large)
            chunks = []
            for c in doc.get("chunks", []):
                chunk_copy = {k: v for k, v in c.items() if k != "embedding"}
                chunks.append(chunk_copy)
            result["chunks"] = chunks
        return result

    # ---- Search ----

    def _embeddings_enabled(self) -> bool:
        """Check if embedding is available (lazy check, cached)."""
        if self._embedding_available is not None:
            return self._embedding_available
        if self.model_client is None:
            self._embedding_available = False
            return False
        # Try a tiny embedding to verify connectivity
        try:
            self.model_client.embed(["test"])
            self._embedding_available = True
        except Exception:
            self._embedding_available = False
        return self._embedding_available

    def _compute_embeddings_batched(self, texts: list[str]) -> list[list[float]]:
        """Compute embeddings in batches to respect API limits."""
        all_vectors = []
        for i in range(0, len(texts), self.EMBEDDING_BATCH_SIZE):
            batch = texts[i:i + self.EMBEDDING_BATCH_SIZE]
            vectors = self.model_client.embed(batch)
            all_vectors.extend(vectors)
        return all_vectors

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if len(a) != len(b) or not a:
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def _vector_search(self, query: str, top_k: int = 5) -> list[dict]:
        """Semantic search using vector embeddings."""
        if not self._embeddings_enabled():
            return []
        try:
            query_vec = self.model_client.embed([query])[0]
        except Exception:
            return []

        scored = []
        for doc in self._index["documents"]:
            if doc.get("status") != "parsed":
                continue
            for chunk in doc.get("chunks", []):
                emb = chunk.get("embedding")
                if not emb:
                    continue
                sim = self._cosine_similarity(query_vec, emb)
                if sim > 0.1:  # Minimum threshold
                    result = {
                        "doc_id": doc["id"],
                        "filename": doc["filename"],
                        "chunk_idx": chunk["idx"],
                        "text": chunk["text"],
                        "score": sim,
                        "search_type": "vector",
                    }
                    if "page" in chunk:
                        result["page"] = chunk["page"]
                    scored.append(result)

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Hybrid search: combines vector similarity + keyword matching.

        Vector results are weighted higher (semantic relevance).
        Keyword results fill in when embeddings aren't available.
        """
        vector_results = self._vector_search(query, top_k=top_k)

        # If we got enough vector results, return them directly
        if len(vector_results) >= top_k:
            return vector_results

        # Also do keyword search to fill gaps and provide fallback
        keyword_results = self._keyword_search(query, top_k=top_k)

        # Merge: vector results first, then keyword results that aren't duplicates
        seen = set()
        merged = []
        for r in vector_results:
            key = (r["doc_id"], r["chunk_idx"])
            if key not in seen:
                seen.add(key)
                merged.append(r)
        for r in keyword_results:
            key = (r["doc_id"], r["chunk_idx"])
            if key not in seen:
                seen.add(key)
                r["search_type"] = "keyword"
                merged.append(r)

        return merged[:top_k]

    def _keyword_search(self, query: str, top_k: int = 5) -> list[dict]:
        """Keyword search across document chunks (fallback method)."""
        query_terms = set(query.lower().split())
        if not query_terms:
            return []

        scored = []
        for doc in self._index["documents"]:
            if doc.get("status") != "parsed":
                continue
            for chunk in doc.get("chunks", []):
                chunk_lower = chunk["text"].lower()
                score = sum(1 for term in query_terms if term in chunk_lower)
                if score > 0:
                    result = {
                        "doc_id": doc["id"],
                        "filename": doc["filename"],
                        "chunk_idx": chunk["idx"],
                        "text": chunk["text"],
                        "score": score / len(query_terms),
                    }
                    if "page" in chunk:
                        result["page"] = chunk["page"]
                    scored.append(result)

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    # ---- Q&A ----

    def build_context(self, query: str, max_chars: int = 3000) -> str:
        """Build a context string from search results for LLM Q&A."""
        results = self.search(query, top_k=5)
        if not results:
            return ""
        parts = []
        total = 0
        for r in results:
            header = f"[{r['filename']} (chunk {r['chunk_idx']})]"
            block = f"{header}\n{r['text']}"
            if total + len(block) > max_chars:
                break
            parts.append(block)
            total += len(block)
        return "\n\n---\n\n".join(parts)

    # ---- LLM Wiki ----

    def generate_summary(self, doc_id: str) -> dict:
        """Generate a structured wiki-style summary card for a document.

        Returns a dict with keys: topic, concepts, section_summaries, data_notes.
        Falls back to a simple extractive summary when no model_client is available.
        """
        doc = self.get_document(doc_id)
        if not doc:
            return {"error": "Document not found."}
        if doc.get("status") != "parsed":
            return {"error": "Document not yet parsed."}

        chunks = doc.get("chunks", [])
        if not chunks:
            return {"error": "Document has no chunks."}

        full_text = "\n".join(c["text"] for c in chunks)
        full_text = full_text[:8000]  # cap input length

        if self.model_client is None:
            # Fallback: simple extractive summary (first 500 chars + chunk count)
            return {
                "topic": doc["filename"],
                "concepts": [],
                "section_summaries": [full_text[:500]],
                "data_notes": f"{len(chunks)} chunk(s) extracted.",
                "method": "extractive",
            }

        prompt = (
            "请为以下文档生成结构化摘要卡片（JSON 格式）。\n"
            f"文件名: {doc['filename']}\n"
            f"类型: {doc.get('ext', 'unknown')}\n\n"
            f"文档内容:\n{full_text}\n\n"
            "请输出 JSON，包含以下字段:\n"
            '  "topic": "一句话概括文档主题",\n'
            '  "concepts": ["关键概念1", "关键概念2", ...],\n'
            '  "section_summaries": ["摘要段落1", "摘要段落2", ...],\n'
            '  "data_notes": "重要数据/表格说明"\n'
        )

        messages = [
            {"role": "system", "content": "你是一个文档摘要助手，总是输出合法的 JSON。"},
            {"role": "user", "content": prompt},
        ]

        try:
            text, _usage = self.model_client.complete(messages, max_new_tokens=1024)
            # Try parsing JSON
            import json as _json
            # Strip markdown code fences if present
            cleaned = text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1]
            if cleaned.endswith("```"):
                cleaned = cleaned.rsplit("```", 1)[0]
            cleaned = cleaned.strip()
            summary = _json.loads(cleaned)
            summary["method"] = "llm"
            return summary
        except Exception as e:
            return {
                "topic": doc["filename"],
                "concepts": [],
                "section_summaries": [full_text[:500]],
                "data_notes": f"LLM summary failed: {e}",
                "method": "extractive",
            }
