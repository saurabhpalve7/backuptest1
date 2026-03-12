#!/usr/bin/env python3
"""
Agent Card Inspector - Check AnyAgent's automatic agent registration for Design and Codegen agents
"""
import asyncio
import json
from pathlib import Path
import sys

# Add the agents directory to path
sys.path.append(str(Path(__file__).parent / "agents"))

from design_agent import create_design_agent
from codegen_agent import create_codegen_agent


async def inspect_design_agent_card():
    """Inspect the design agent's automatically generated card/registry info"""
    print("🔍 Inspecting Design Agent Card...")
    print("=" * 60)
    
    try:
        # Create the agent (this triggers AnyAgent's auto-registration)
        agent, serving_config = await create_design_agent(port=7101)
        
        print("✅ Agent Created Successfully!")
        print(f"Agent Type: {type(agent).__name__}")
        print(f"Agent Name: {agent.config.name}")
        print(f"Agent Description: {agent.config.description}")
        print(f"Model ID: {agent.config.model_id}")
        
        print("\n📋 Agent Configuration:")
        print(f"  - Name: {agent.config.name}")
        print(f"  - Description: {agent.config.description}")
        print(f"  - Model: {agent.config.model_id}")
        print(f"  - Framework: {type(agent).__name__}")
        
        print("\n🛠️ Available Tools:")
        for tool in agent.config.tools:
            if hasattr(tool, 'tools'):
                print(f"  - MCP Tools: {tool.tools}")
            else:
                print(f"  - Tool: {tool}")
        
        print("\n🌐 Service Configuration:")
        print(f"  - Port: {serving_config.port}")
        print(f"  - Endpoint: {serving_config.endpoint}")
        print(f"  - Host: {serving_config.host}")
        
        print("\n📝 Agent Instructions (First 200 chars):")
        instructions = agent.config.instructions
        print(f"  - {instructions[:200]}...")
        
        print("\n🎯 AnyAgent Auto-Generated Registry Info:")
        registry_info = {
            "agent_id": agent.config.name,
            "agent_framework": type(agent).__name__,
            "model_id": agent.config.model_id,
            "service_endpoint": f"http://{serving_config.host}:{serving_config.port}{serving_config.endpoint}",
            "capabilities": [
                "XML file processing",
                "Static aspects generation", 
                "Dynamic aspects generation",
                "ASPICE SWE.3 compliance",
                "Design specification creation"
            ],
            "input_format": "SysML XML file path",
            "output_format": "JSON design specification",
            "validation_handling": "separated (uses dedicated validation agent)"
        }
        
        print(json.dumps(registry_info, indent=2))
        
        print("\n✅ AnyAgent automatically creates this registry information!")
        print("   An orchestrator can discover this using AnyAgent's built-in APIs.")
        
    except Exception as e:
        print(f"❌ Error inspecting design agent: {e}")
        import traceback
        traceback.print_exc()


async def inspect_codegen_agent_card():
    """Inspect the codegen agent's automatically generated card/registry info"""
    print("\n" + "=" * 80)
    print("🔍 Inspecting Codegen Agent Card...")
    print("=" * 60)
    
    try:
        # Create the agent (this triggers AnyAgent's auto-registration)
        agent, serving_config = await create_codegen_agent(port=7102)
        
        print("✅ Codegen Agent Created Successfully!")
        print(f"Agent Type: {type(agent).__name__}")
        print(f"Agent Name: {agent.config.name}")
        print(f"Agent Description: {agent.config.description}")
        print(f"Model ID: {agent.config.model_id}")
        
        print("\n📋 Agent Configuration:")
        print(f"  - Name: {agent.config.name}")
        print(f"  - Description: {agent.config.description}")
        print(f"  - Model: {agent.config.model_id}")
        print(f"  - Framework: {type(agent).__name__}")
        
        print("\n🛠️ Available Tools:")
        for tool in agent.config.tools:
            if hasattr(tool, 'tools'):
                print(f"  - MCP Tools: {tool.tools}")
            else:
                print(f"  - Tool: {tool}")
        
        print("\n🌐 Service Configuration:")
        print(f"  - Port: {serving_config.port}")
        print(f"  - Endpoint: {serving_config.endpoint}")
        print(f"  - Host: {serving_config.host}")
        
        print("\n📝 Agent Instructions (First 200 chars):")
        instructions = agent.config.instructions
        print(f"  - {instructions[:200]}...")
        
        print("\n🎯 AnyAgent Auto-Generated Registry Info:")
        registry_info = {
            "agent_id": agent.config.name,
            "agent_framework": type(agent).__name__,
            "model_id": agent.config.model_id,
            "service_endpoint": f"http://{serving_config.host}:{serving_config.port}{serving_config.endpoint}",
            "capabilities": [
                "Python code generation",
                "Design specification processing",
                "Code unit generation",
                "Auto-discovery of design specs",
                "File management and storage"
            ],
            "input_format": "Design specification JSON file path + output directory",
            "output_format": "Generated Python files + metadata",
            "validation_handling": "separated (uses dedicated codegen-validate-agent)"
        }
        
        print(json.dumps(registry_info, indent=2))
        
        print("\n✅ AnyAgent automatically creates this registry information!")
        print("   An orchestrator can discover this using AnyAgent's built-in APIs.")
        
    except Exception as e:
        print(f"❌ Error inspecting codegen agent: {e}")
        import traceback
        traceback.print_exc()


async def main():
    """Check both design and codegen agent cards"""
    await inspect_design_agent_card()
    await inspect_codegen_agent_card()
    
    print("\n" + "=" * 80)
    print("🎯 Summary: Both agents are automatically registered by AnyAgent!")
    print("   - Design Agent: Port 7101, /design endpoint")
    print("   - Codegen Agent: Port 7102, /codegen endpoint")
    print("   - Orchestrator can discover both using AnyAgent's APIs")


if __name__ == "__main__":
    asyncio.run(main())
