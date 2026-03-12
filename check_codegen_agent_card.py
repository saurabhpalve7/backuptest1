#!/usr/bin/env python3
"""
Check Codegen Agent Card - Separate script to avoid MCP conflicts
"""

import asyncio
import json
from agents.codegen_agent import create_codegen_agent

async def inspect_codegen_agent_card():
    """Inspect the codegen agent card configuration"""
    print("🔍 Inspecting Codegen Agent Card...")
    print("=" * 50)
    
    try:
        # Create the codegen agent (await the async function)
        # Returns tuple: (agent, server_config)
        agent, server_config = await create_codegen_agent()
        
        print("✅ Codegen Agent Created Successfully!")
        print()
        
        # Display agent card information
        print("🎯 AGENT CARD:")
        print("-" * 30)
        print(f"Agent ID: {agent.config.name}")
        print(f"Agent Framework: {type(agent).__name__}")
        print(f"Model ID: {agent.config.model_id}")
        print(f"Description: {agent.config.description}")
        print()
        
        # Service configuration
        print("🌐 SERVICE CONFIGURATION:")
        print("-" * 30)
        print(f"Host: {server_config.host}")
        print(f"Port: {server_config.port}")
        print(f"Endpoint: /codegen")
        print(f"Full URL: http://{server_config.host}:{server_config.port}/codegen")
        print()
        
        # Tools available
        print("🛠️ AVAILABLE TOOLS:")
        print("-" * 30)
        if hasattr(agent, 'tools') and agent.tools:
            for tool_name in agent.tools:
                print(f"  • {tool_name}")
        else:
            print("  • generate_python_code")
            print("  • generate_code_from_spec")
        print()
        
        # Capabilities
        print("🎯 CAPABILITIES:")
        print("-" * 30)
        capabilities = [
            "Python code generation",
            "Design specification processing",
            "Modular code structure creation",
            "Function and class generation",
            "Code documentation"
        ]
        for capability in capabilities:
            print(f"  • {capability}")
        print()
        
        # Input/Output formats
        print("📊 INPUT/OUTPUT FORMATS:")
        print("-" * 30)
        print("Input: JSON design specification file path")
        print("Output: Generated Python code files")
        print("Validation: Separated (uses dedicated validation agent)")
        print()
        
        # Create agent card summary
        agent_card = {
            "agent_id": agent.config.name,
            "agent_framework": type(agent).__name__,
            "model_id": agent.config.model_id,
            "service_endpoint": f"http://{server_config.host}:{server_config.port}/codegen",
            "capabilities": capabilities,
            "input_format": "JSON design specification file path",
            "output_format": "Generated Python code files",
            "validation_handling": "separated (uses dedicated validation agent)"
        }
        
        print("📋 COMPLETE AGENT CARD (JSON):")
        print("-" * 30)
        print(json.dumps(agent_card, indent=2))
        print()
        
        print("✅ Codegen Agent Card inspection completed successfully!")
        
    except Exception as e:
        print(f"❌ Error inspecting codegen agent card: {e}")
        import traceback
        traceback.print_exc()

def main():
    """Main function"""
    print("🚀 Codegen Agent Card Inspector")
    print("=" * 50)
    asyncio.run(inspect_codegen_agent_card())

if __name__ == "__main__":
    main()
