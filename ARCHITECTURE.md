# UC3 A2A Pipeline Architecture

## Overview

The repository orchestrates a multi-agent workflow for transforming SysML system models into detailed ASPICE-compliant designs, executable Python modules, and validation reports. Agents expose HTTP A2A endpoints backed by a shared FastMCP tool server that handles SysML parsing, LLM prompting, code generation, and Ruff-based linting. CLI clients provide single-run entry points for each stage and persist artifacts under `uc3_a2a_pipeline/out`.

```mermaid
flowchart LR
    subgraph Tools["mcp_server/combined_tools.py"]
        XMLParser["_parse_sysml_xml\n+ prompt builders"]
        DesignTools["generate_detailed_design\n(generate_static_aspects,\ngenerate_dynamic_aspects)"]
        CodeTool["generate_code_from_file\n→ _generate_code_units\n→ _store_generated_code"]
        ValidateTool["validate_generated_code\n(Ruff + reports)"]
    end

    subgraph Agents
        DesignAgent["agents/design_agent.py\n/design endpoint"]
        CodegenAgent["agents/codegen_agent.py\n/codegen endpoint"]
        ValidateAgent["agents/codegen_validate.py\n/codegen-validate endpoint"]
        AspiceAgent["agents/Validation_agent.py\n/validate endpoint"]
    end

    subgraph Clients
        DesignClient["clients/design_client.py"]
        CodegenClient["clients/codegen_client.py"]
        ValidateClient["clients/codegen_validate_client.py"]
    end

    SysML["Cal_Sysml.xml\n(SysML input)"]
    OutDir["uc3_a2a_pipeline/out\n(detailed_design_spec.json,\n generated_code/, reports)"]
    Env[".env\n(OpenAI key, ports)"]

    SysML --> DesignClient --> DesignAgent --> DesignTools
    DesignTools -->|design_spec| OutDir
    OutDir --> CodegenClient --> CodegenAgent --> CodeTool -->|Python modules + metadata| OutDir
    OutDir --> ValidateClient --> ValidateAgent --> ValidateTool -->|Ruff reports| OutDir
    DesignAgent -->|optional validation prompt| AspiceAgent
    AspiceAgent -->|compliance report| OutDir
    Env -.-> Agents
```

## Pipeline Components
- **SysML Source** (`Cal_Sysml.xml`) supplies requirements, architecture blocks, and traceability that seed the downstream pipeline.
- **FastMCP Tool Host** (`mcp_server/combined_tools.py`) centralizes parsing, prompt generation, LLM code generation, metadata recording, and Ruff validation exposed as callable tools.
- **Agents** (`agents/*.py`) wrap the tool host with AnyAgent A2A services, providing `/design`, `/codegen`, `/codegen-validate`, and `/validate` endpoints.
- **Clients** (`clients/*.py`) are CLI helpers that call the respective endpoints, manage inputs/outputs, and ensure results are written to disk.
- **Artifacts Directory** (`uc3_a2a_pipeline/out`) stores generated design specifications, Python modules, metadata sidecars, Ruff reports, and ASPICE validation summaries.

## Execution Flow
1. Run the design agent (or client) with a SysML XML file to produce a detailed design JSON that combines static and dynamic prompts.
2. Invoke the code generation agent using the design spec path; the agent calls the LLM to create Python modules and writes metadata for traceability.
3. Validate the generated modules via the validation agent, which shells out to Ruff with auto-fix and emits per-file JSON reports.
4. Optionally, submit the design spec to the ASPICE validation agent for compliance scoring and recommendations.

## Environment & Dependencies
- `.env` provides `OPENAI_API_KEY` plus port overrides used by each agent.
- Core dependencies include `fastmcp`, `any_agent`, `anyio`, `python-dotenv`, `openai`, and `ruff` (for linting when present on the path).
- Agents rely on HTTP A2A communication; the shared tool server runs as a stdio subprocess launched per agent.

## Key Outputs
- `uc3_a2a_pipeline/out/detailed_design_spec.json` (and timestamped variants): SWE.3-compliant design documentation.
- `uc3_a2a_pipeline/out/generated_code/*.py`: Generated modules for each architecture block alongside `.metadata.json` files.
- Ruff validation reports (`*.validation.json`) and ASPICE compliance summaries (`aspice_validation_report.json`) for auditing.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant User
    participant DesignClient
    participant DesignAgent
    participant MCPServer as FastMCP Tools
    participant CodegenAgent
    participant ValidationAgent
    participant OutDir as Output Store

    User->>DesignClient: Provide SysML XML path
    DesignClient->>DesignAgent: HTTP /design request
    DesignAgent->>MCPServer: invoke generate_detailed_design
    MCPServer-->>DesignAgent: Detailed design spec
    DesignAgent-->>DesignClient: design_spec JSON
    DesignClient->>OutDir: Save detailed_design_spec.json

    User->>CodegenAgent: HTTP /codegen request (design spec path)
    CodegenAgent->>MCPServer: invoke generate_code_from_file
    MCPServer-->>CodegenAgent: Generated Python modules + metadata
    CodegenAgent->>OutDir: Persist code and metadata

    User->>ValidationAgent: HTTP /codegen-validate request (file paths)
    ValidationAgent->>MCPServer: invoke validate_generated_code
    MCPServer-->>ValidationAgent: Ruff report results
    ValidationAgent->>OutDir: Store validation reports
    ValidationAgent-->>User: Return validation summary
```
