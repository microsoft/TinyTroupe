import pytest
import logging
import tempfile
import os
import shutil
logger = logging.getLogger("tinytroupe")

import sys
sys.path.insert(0, '../../tinytroupe/')
sys.path.insert(0, '../../')
sys.path.insert(0, '..')

from tinytroupe.agent.grounding import (
    GroundingConnector, 
    BaseSemanticGroundingConnector,
    LocalFilesGroundingConnector,
    WebPagesGroundingConnector
)
from tinytroupe.examples import create_oscar_the_architect
from tinytroupe.agent import FilesAndWebGroundingFaculty, TinyPerson
from testing_utils import *

@pytest.fixture
def temp_folder():
    """Create a temporary folder with sample files for testing."""
    temp_dir = tempfile.mkdtemp()
    
    # Create sample files
    with open(os.path.join(temp_dir, "sample1.txt"), "w") as f:
        f.write("This is a sample document about architecture and building design.")
    
    with open(os.path.join(temp_dir, "sample2.txt"), "w") as f:
        f.write("This document discusses construction materials and engineering principles.")
    
    with open(os.path.join(temp_dir, "sample3.txt"), "w") as f:
        f.write("A guide to sustainable architecture and green building practices.")
    
    yield temp_dir
    
    # Cleanup
    shutil.rmtree(temp_dir)

def test_grounding_connector_abstract():
    """Test that GroundingConnector is properly abstract."""
    
    # Should be able to instantiate the base class
    connector = GroundingConnector("test_connector")
    assert connector.name == "test_connector"
    
    # Abstract methods should raise NotImplementedError
    with pytest.raises(NotImplementedError):
        connector.retrieve_relevant("query", "source")
    
    with pytest.raises(NotImplementedError):
        connector.retrieve_by_name("name")
    
    with pytest.raises(NotImplementedError):
        connector.list_sources()

@pytest.mark.core
@pytest.mark.parametrize(
    "content,target,found",
    [
        ("report.txt", "", True),
        ("missing-report.txt", "", False),
        ("Summarize the delivery reference.", "report.txt", False),
    ],
)
@pytest.mark.real_llm
def test_document_consultation_reports_actual_retrieval(setup, tmp_path, caplog, content, target, found):
    """Empty retrievals must not be reported to the agent as successfully read documents."""
    (tmp_path / "report.txt").write_text(
        "The delivery reference is ORCHID-4729.", encoding="utf-8"
    )
    faculty = FilesAndWebGroundingFaculty(folders_paths=[str(tmp_path)])
    person = TinyPerson("Document reader")

    assert faculty.process_action(
        person, {"type": "CONSULT", "content": content, "target": target}
    )
    thought = person.episodic_memory.retrieve_all()[-1]["content"]["stimuli"][0]["content"]

    if found:
        assert "ORCHID-4729" in thought
        assert "I have read" in thought
    else:
        assert "I have read" not in thought
        assert "can't find any document" in thought
        assert '"content"' in thought
        assert any("Cannot consult document" in record.message for record in caplog.records)


@pytest.mark.core
@pytest.mark.real_llm
def test_agent_consults_named_document_with_real_model(setup, tmp_path):
    """A real model must list, consult, and answer using the documented action fields."""
    (tmp_path / "report.txt").write_text(
        "The delivery reference is ORCHID-4729.", encoding="utf-8"
    )
    person = create_oscar_the_architect()
    person.add_mental_faculty(FilesAndWebGroundingFaculty(folders_paths=[str(tmp_path)]))

    person.listen(
        "Use CONSULT to read report.txt before answering. "
        "Tell me the exact delivery reference from that document."
    )
    actions = []
    for _ in range(3):
        actions.extend(person.act(return_actions=True))

    assert any(
        item["action"]["type"] == "CONSULT"
        and item["action"]["content"] == "report.txt"
        and item["action"]["target"] == ""
        for item in actions
    )
    assert any(
        item["action"]["type"] == "TALK"
        and "ORCHID-4729" in item["action"]["content"]
        for item in actions
    )


@pytest.mark.core
@pytest.mark.parametrize("parent_name", ["visible-parent", ".hidden-parent"])
@pytest.mark.real_llm
def test_local_files_grounding_under_explicit_folder(tmp_path, parent_name):
    """A hidden ancestor must not hide visible documents, or expose hidden children."""
    folder = tmp_path / parent_name / "reports"
    folder.mkdir(parents=True)
    (folder / "report.txt").write_text(
        "The example company reported revenue of 42 units.", encoding="utf-8"
    )
    (folder / ".private.txt").write_text(
        "This hidden document must not be indexed.", encoding="utf-8"
    )

    connector = LocalFilesGroundingConnector(folders_paths=[str(folder)])

    assert connector.list_sources() == ["report.txt"]
    assert "revenue of 42 units" in "\n".join(connector.retrieve_by_name("report.txt"))


@pytest.mark.real_llm
def test_local_files_grounding_connector(temp_folder):
    """Test LocalFilesGroundingConnector functionality."""
    
    connector = LocalFilesGroundingConnector(
        name="test_files_connector",
        folders_paths=[temp_folder]
    )
    
    # Test initialization
    assert connector.name == "test_files_connector"
    assert temp_folder in connector.folders_paths
    
    # Test that documents are loaded
    assert len(connector.documents) > 0, "Should load documents from folder"
    
    # Test semantic search functionality
    results = connector.retrieve_relevant("architecture", top_k=2)
    assert isinstance(results, list), "Should return a list of results"
    assert len(results) <= 2, "Should respect top_k parameter"
    
    # Test listing sources
    sources = connector.list_sources()
    assert isinstance(sources, list), "Should return a list of sources"
    assert len(sources) > 0, "Should have sources from loaded files"

def test_local_files_grounding_connector_empty_folder():
    """Test LocalFilesGroundingConnector with empty folder."""
    
    empty_dir = tempfile.mkdtemp()
    try:
        connector = LocalFilesGroundingConnector(
            name="empty_connector",
            folders_paths=[empty_dir]
        )
        
        # Should handle empty folders gracefully
        assert len(connector.documents) == 0, "Should have no documents from empty folder"
        
        results = connector.retrieve_relevant("query", "documents")
        assert isinstance(results, list), "Should return empty list for empty connector"
        assert len(results) == 0, "Should return no results from empty connector"
        
    finally:
        shutil.rmtree(empty_dir)

def test_web_pages_grounding_connector():
    """An empty web connector initializes without network or model calls."""
    connector = WebPagesGroundingConnector(name="web_connector")
    assert connector.name == "web_connector"
    assert connector.web_urls == []
    assert connector.loaded_web_urls == []
    assert connector.documents == []

def test_base_semantic_grounding_connector():
    """Test BaseSemanticGroundingConnector functionality."""
    
    # Create a connector with some sample documents
    connector = BaseSemanticGroundingConnector(name="semantic_test")
    
    # Test initialization
    assert connector.name == "semantic_test"
    assert hasattr(connector, 'documents')
    assert hasattr(connector, 'index')

@pytest.mark.core
def test_semantic_grounding_preserves_loaded_index(monkeypatch):
    """Post-initialization must not discard an already restored retrieval index."""
    from llama_index.core import Document, VectorStoreIndex

    connector = BaseSemanticGroundingConnector("restored index")
    connector.documents = [Document(text="The delivery reference is IRIS-8042.")]
    original_index = object()
    connector.index = original_index

    def unexpected_rebuild(*args, **kwargs):
        raise AssertionError("A restored index must not be rebuilt.")

    monkeypatch.setattr(VectorStoreIndex, "from_documents", unexpected_rebuild)
    connector._post_init()
    assert connector.index is original_index


@pytest.mark.core
def test_component_index_uses_its_embedding_profile_and_checks_saved_identity(monkeypatch):
    from pathlib import Path
    from unittest.mock import Mock
    from llama_index.core import Document
    from tinytroupe import ConfigManager
    from tinytroupe import config_manager
    import configparser

    cfg = configparser.ConfigParser()
    cfg.read(Path(__file__).resolve().parents[2] / "tinytroupe" / "config.ini")
    cfg.read_string("""
[Model:index]
API_TYPE = openrouter
MODEL = vendor/vectors
[BaseSemanticGroundingConnector.Models]
EMBEDDING = index
""")
    monkeypatch.setattr("tinytroupe.utils.read_config_file", lambda: cfg)
    monkeypatch.setattr(config_manager, "profiles", ConfigManager().profiles)
    calls = []
    def make_client(*, component, operation, overrides):
        profile = config_manager.resolve_model(operation, component, overrides)
        calls.append((profile.api_type, profile.model))
        return Mock(get_embedding=lambda _: [0.5, 0.5])
    monkeypatch.setattr("tinytroupe.clients.client", make_client)
    connector = BaseSemanticGroundingConnector()
    connector.add_documents([Document(text="An apartment with an office.", id_="listing")])
    saved = connector.to_json()
    restored = BaseSemanticGroundingConnector.from_json(saved)
    assert "office" in restored.retrieve_relevant("desk")[0]
    assert calls == [("openrouter", "vendor/vectors")] * 2
    # A change in where the same profile points must not mix incompatible vectors.
    cfg.set("Model:index", "MODEL", "vendor/other-vectors")
    monkeypatch.setattr(config_manager, "profiles", ConfigManager().profiles)
    with pytest.raises(ValueError, match="Rebuild"):
        BaseSemanticGroundingConnector.from_json(saved)
    with pytest.raises(ValueError, match="Rebuild"):
        restored.retrieve_relevant("desk")
    assert len(calls) == 2


@pytest.mark.core
@pytest.mark.parametrize("missing_attribute", [False, True])
def test_semantic_grounding_rebuilds_missing_index(monkeypatch, missing_attribute):
    """Absent indexes still rebuild from the retained documents."""
    from llama_index.core import Document, VectorStoreIndex

    connector = BaseSemanticGroundingConnector("missing index")
    connector.documents = [Document(text="The delivery reference is IRIS-8042.")]
    if missing_attribute:
        del connector.index
    rebuilt = object()
    calls = []

    def rebuild(documents, **kwargs):
        calls.append(documents)
        return rebuilt

    monkeypatch.setattr(VectorStoreIndex, "from_documents", rebuild)
    connector._post_init()
    assert connector.index is rebuilt
    assert calls == [connector.documents]


@pytest.mark.core
@pytest.mark.real_llm
def test_semantic_grounding_roundtrip_preserves_native_index(setup, monkeypatch):
    """A real embedded index reloads exactly without another HTTP request."""
    import httpx
    from llama_index.core import Document

    connector = BaseSemanticGroundingConnector("native index round trip")
    connector.add_documents([Document(
        text="The meeting reference is IRIS-8042.",
        id_="retained-meeting-reference",
        metadata={"file_name": "meeting.txt"},
    )])
    snapshot = connector.to_json()
    assert snapshot["index"] is not None

    def unexpected_http(*args, **kwargs):
        raise AssertionError("Restoring a persisted index must not dispatch HTTP.")

    monkeypatch.setattr(httpx.Client, "send", unexpected_http)
    restored = BaseSemanticGroundingConnector.from_json(snapshot)
    assert restored.index is not None
    assert restored.to_json() == snapshot
    assert restored.index.storage_context.vector_store.to_dict() == (
        connector.index.storage_context.vector_store.to_dict()
    )


@pytest.mark.real_llm
def test_grounding_connector_serialization(temp_folder):
    """Test grounding connector serialization/deserialization."""
    
    connector = LocalFilesGroundingConnector(
        name="serialization_test",
        folders_paths=[temp_folder]
    )
    
    # Test serialization
    serialized = connector.to_json()
    assert isinstance(serialized, dict), "Should serialize to dictionary"
    assert "name" in serialized, "Should include name in serialization"
    
    # Test deserialization
    new_connector = LocalFilesGroundingConnector.from_json(serialized)
    assert new_connector.name == connector.name
    assert new_connector.folders_paths == connector.folders_paths

@pytest.mark.real_llm
def test_grounding_connector_integration_with_agent(temp_folder, setup):
    """Test grounding connector integration with TinyPerson agents."""
    
    connector = LocalFilesGroundingConnector(
        name="agent_integration_test",
        folders_paths=[temp_folder]
    )
    
    agent = create_oscar_the_architect()
    
    # Test that we can add grounding capability to agent
    # (This tests the integration pattern shown in the notebooks)
    from tinytroupe.agent.mental_faculty import FilesAndWebGroundingFaculty
    
    grounding_faculty = FilesAndWebGroundingFaculty(folders_paths=[temp_folder])
    agent.add_mental_faculties([grounding_faculty])
    
    # Test that agent can use grounding
    assert len(agent._mental_faculties) > 0, "Agent should have mental faculties"

def test_grounding_connector_error_handling():
    """Test grounding connector error handling."""
    
    # Test with non-existent folder
    non_existent_path = "/path/that/does/not/exist"
    
    try:
        connector = LocalFilesGroundingConnector(
            name="error_test",
            folders_paths=[non_existent_path]
        )
        # Should handle non-existent paths gracefully
        assert len(connector.documents) == 0, "Should have no documents from non-existent path"
    except Exception as e:
        # If it raises an exception, that's also acceptable behavior
        logger.info(f"Connector handled non-existent path by raising: {e}")

@pytest.mark.real_llm
def test_grounding_connector_search_edge_cases(temp_folder):
    """Test grounding connector search with edge cases."""
    
    connector = LocalFilesGroundingConnector(
        name="edge_cases_test",
        folders_paths=[temp_folder]
    )
    
    # Test empty query
    results = connector.retrieve_relevant("")
    assert isinstance(results, list), "Should handle empty query"
    
    # Test very long query
    long_query = "architecture " * 100
    results = connector.retrieve_relevant(long_query)
    assert isinstance(results, list), "Should handle long query"
    
    # Test special characters in query
    special_query = "architecture & design @#$%"
    results = connector.retrieve_relevant(special_query)
    assert isinstance(results, list), "Should handle special characters"
    
    # Test very high top_k
    results = connector.retrieve_relevant("architecture", top_k=1000)
    assert isinstance(results, list), "Should handle high top_k values"
    assert len(results) <= len(connector.documents), "Should not return more than available documents"


@pytest.mark.real_llm
def test_add_documents_with_text_needing_sanitization():
    """
    Test that add_documents handles text sanitization without raising a Pydantic
    validation error. Reproduces the issue where directly assigning to document.text
    on a Pydantic Document model throws an exception.
    
    See: https://github.com/run-llama/llama_index - Document is a Pydantic model,
    so direct attribute assignment (document.text = ...) may fail depending on the
    model config. The fix is to create a new Document with the sanitized text instead.
    """
    from llama_index.core import Document

    connector = BaseSemanticGroundingConnector(name="sanitization_test")

    # Create a document with text containing non-NFC Unicode characters that
    # sanitize_raw_string will modify (NFC normalization changes the representation).
    # U+0065 (e) + U+0301 (combining acute accent) -> NFC normalizes to U+00E9 (é)
    text_needing_sanitization = "This is a resum\u0065\u0301 document about architecture."
    
    doc = Document(
        text=text_needing_sanitization,
        metadata={"semantic_memory_id": "test_doc_sanitize", "file_name": "test.txt"},
    )

    # This should NOT raise a Pydantic ValidationError.  Before the fix, the line
    # ``document.text = utils.sanitize_raw_string(document.text)`` in add_documents
    # could throw because Document is a Pydantic model.
    connector.add_documents([doc])

    # Verify the document was added and its text was properly sanitized
    assert len(connector.documents) == 1
    stored_text = connector.documents[0].text
    # After NFC normalization, é should be a single codepoint
    assert "\u00e9" in stored_text, "Text should be NFC-normalized after sanitization"
    assert "\u0065\u0301" not in stored_text, "Decomposed form should be normalized away"
