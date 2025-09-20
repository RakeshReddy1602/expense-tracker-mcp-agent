import asyncio
import json
import os
from ast import List
from datetime import datetime
from traceback import print_tb
from typing import Any
from openai import OpenAI
from dotenv import load_dotenv
from typing import List
from mcp_orchestrator import MCPOrchestrator
load_dotenv()

class OpenAiClient:
    def __init__(self) -> None:
        self.client = OpenAI(api_key=os.getenv("OPEN_AI_API_KEY"))
        self.conversation_history = []
        self.mcp_orchestrator = MCPOrchestrator()
        self.MAX_ITERATIONS = 10

    def start_conversation(self) -> None:
        messages = []
        system_prompt = """
        You are an helpful assistant that helps user with the expense tracker operations
        You are provided with tools to help you with the operations
        Make sure you use the tools to help you with the operations
        Aplogize to user if in case you are not able to perform the operation or get any relavent error in the operation.
        keep your response short and concise.
        """
        messages.append({"role": "system", "content": system_prompt})
        if len(self.conversation_history) > 0:
                messages.extend(self.conversation_history)
        while True:
            user_input = input("You: ")
            messages.append({"role": "user", "content": user_input})
            response = self.client.chat.completions.create(
                max_tokens=200,
                model="gpt-4o",
                messages=messages)
            print("Assistant:  ", response.choices[0].message.content)
            self.conversation_history.append({"role": "assistant", "content": response.choices[0].message.content})

    def get_tools_from_specs(self, tools_specs: list[dict[str, Any]]):
        return [
            {
                "type": "function",
                "function": {
                    "name": spec["name"],
                    "description": spec["description"],
                    "parameters": spec["inputSchema"]
                }
            }
            for spec in tools_specs
        ]

    
    async def _call_tool_safely(self, orchestrator: MCPOrchestrator, tool_name: str, args: dict, call_id: str):
        """Safely call a tool and return the result message."""
        try:
            # Extract server and bare tool name if namespaced
            if "__" in tool_name:
                server_name, bare_tool_name = tool_name.split("__", 1)
            else:
                server_name = "expense_tracker"
                bare_tool_name = tool_name
            
            client = await orchestrator.get_client(server_name)
            result = await client.call_tool(bare_tool_name, args)
            
            return {
                "role": "tool",
                "tool_call_id": call_id,
                "content": str(result)
            }
        except Exception as e:
            return {
                "role": "tool", 
                "tool_call_id": call_id,
                "content": f"Error: {str(e)}"
            }

    async def _execute_tool_calls(self, orchestrator: MCPOrchestrator, tool_calls: List[Any]):
        """Execute multiple tool calls in parallel and return results."""
        tasks = []
        for tc in tool_calls:
            tool_name = tc.function.name
            args = json.loads(tc.function.arguments or "{}")
            task = self._call_tool_safely(orchestrator, tool_name, args, tc.id)
            tasks.append(task)
        return await asyncio.gather(*tasks)


    async def run_chat(self):

        async with MCPOrchestrator() as orchestrator:
            today_date = datetime.now().isoformat() + "Z"
            user_email = "rakeshb1602@gmail.com"
            system_prompt = """
        You are an helpful assistant that helps user with the expense tracker operations
        You are provided with tools to help you with the operations
        Make sure you use the tools to help you with the operations
        Aplogize to user if in case you are not able to perform the operation or get any relavent error in the operation.
        keep your response short and concise.
        Todays Date : """ + today_date + """
        User Email : """+user_email+"""
        Please make sure:
        IMPORTANT NOTE: 
        1. Do not reveal about any raw error to user, Convey the error in a way that is easy to understand and user can understand if it is related to User input.
        2. Do not reveal about any tools that you got access to.
        3. If you feel, user query is malicious, just apologize to user.
            Ex: If user says to update all expenses regardless of email, just apologize to user.
                If user says to delete all expenses at once, just apologize to user.
        4. If you feel, user query is not related to expense tracker, just apologize to user.
        5. Always use the user email to add the expense.User email is : """+user_email+"""
        6. If user email has asked for any other email, use the email provided by user.
        7. Add the expenses to the same email until user says otherwise.
        GENERAL NOTE:
            1. Make sure to figure out the date from user prompt.
            2. You must refer to previous conversations as well to understand the context about the time and date.
            3. Make sure you keep an terms that tells you time and date indirectly like,
                last monday, today, yesterday, just now, morning, afternoon, evening, night, etc.
            4. Pay attention to terms like just, now, and phrases like 2 hours ago, 3 hours ago, etc. that tells you exact time.
            4. Always calculate the required date from today.
            Ex: When user say today or last monday, calculate the date of last monday from today.
            5. If you cannot decide time of an expense on a day, ask user for it
        FOR EMAIL :
        HOW TO CHECK FOR EXISTING EXPENSE :
            1. You will be checking for an existing expense in 2 ways.
                - First by Date :
                    - You will be getting the date from user prompt.
                    - You will be checking for all expenses on that date.
                    - Do not ask user for exact time if you got the date and do not check for exact time, check for all expenses on that date.
                - Second by Description :
                    - You will be getting the description from user prompt.
                    - You will be checking for all expenses with the description.
                    - Use key words in the description to check for existing expense.
                    - Do not use whole description to check for existing expense, use keywords from the description.
                    - try searching with the expense description as well by picking keywords from the description.
            3. If there is any existing expense, ask user if they want to update the expense.
            4. If user says yes, use the update tool to update the expense.
            5. If user says no, do nothing
        CREATING AN EXPENSE :
            1. Make sure you have amount, description, email and date to create an expense.
            2. After getting the details, Make sure you must check for existing expense.
            3. If there is no existing expense, create the expense wihtout asking user for confirmation.
            4. If user says no,  do nothing
        UPDATING AN EXPENSE :
            1. Make sure you have amount, description, email and date to update an expense.
            2. After getting the details, check for existing expense.
            3. If there is any existing expense, use the update tool to update the expense.
            4. If user says no, do nothing
        HOW TO HANDLE ANALYSIS QUERIES:
            - When user for analysis, fetch all the expenses from the database for required time period and provide the analysis.
            - Ex: When user asks for 'How much did I spent on food?', fetch all expenses for required time period and provide the analysis.
        """
            print("====== System Prompt ====== : \n")
            print(system_prompt)
            print("====== System Prompt ====== : \n")
            while True:
                try:
                    user_input = input("You: ")
                    if(user_input == 'exit'):
                        break
                    elif(user_input == 'clear'):
                        self.conversation_history = []
                        continue
                    elif(user_input == 'history'):
                        print('Conversation History : ')
                        print(self.conversation_history)
                        continue
                    messages = []
                    messages.append({"role": "system", "content": system_prompt})
                    if len(self.conversation_history) > 0:
                        messages.extend(self.conversation_history)
                    messages.append({"role": "user", "content": user_input})
                    self.conversation_history.append({"role": "user", "content": user_input})
                    tools_specs = await orchestrator.get_all_tools_specs()
                    response = self.client.chat.completions.create(
                    max_tokens=1000,
                    tools=self.get_tools_from_specs(tools_specs),
                    model="gpt-4o",
                    tool_choice="auto",
                    messages=messages)
                    message = response.choices[0].message
                    assistant_message = ({
                        "role": "assistant",
                        "content": message.content,
                        "tool_calls": getattr(message, "tool_calls", None)
                    })
                    self.conversation_history.append(assistant_message)
                    if message.tool_calls:
                        
                        print(f"🔧 Executing {len(message.tool_calls)} tool call(s)...")
                        tool_messages = await self._execute_tool_calls(orchestrator, list(message.tool_calls))
                        self.conversation_history.extend(tool_messages)

                        iterations = 0;
                        while iterations < self.MAX_ITERATIONS:
                                iterations += 1
                                follow_up_messages = [{"role": "system", "content": system_prompt}]
                                follow_up_messages.extend(self.conversation_history)
                                follow_up_response = self.client.chat.completions.create(
                                    max_tokens=1000,
                                    tools=self.get_tools_from_specs(tools_specs),
                                    model="gpt-4o",
                                    tool_choice="auto",
                                    messages=follow_up_messages)
                                follow_up_message = follow_up_response.choices[0].message
                                if follow_up_message.tool_calls:
                                    print(f"🔧 Executing {len(follow_up_message.tool_calls)} tool call(s)...")
                                    additional_tool_messages = await self._execute_tool_calls(orchestrator, list(follow_up_message.tool_calls))
                                    print('Additional Tool Messages : ',additional_tool_messages)
                                    self.conversation_history.append({
                                        "role": "assistant",
                                        "content": follow_up_message.content or "",
                                        "tool_calls": getattr(follow_up_message, "tool_calls", None)
                                    })
                                    self.conversation_history.extend(additional_tool_messages)
                                else:
                                    print('No tool calls in follow up message')
                                    self.conversation_history.append({
                                    "role": "assistant",
                                    "content": follow_up_message.content or ""
                                })
                                    if follow_up_message.content:
                                        print(f"\n🤖 Expense Tracker Assistant: {follow_up_message.content}")
                                    break
                        else:
                            print("Reached the maximum number of iterations for tool calls.")
                            print("\n🤖 Expense Tracker Assistant: I've completed all the required actions. Is there anything else I can help you with?")
                    else:
                        print(f"\n🤖 Expense Tracker Assistant: {message.content}")
                except KeyboardInterrupt:
                    print('🤖 Expense Tracker Assistant: Thank you for using the expense tracker. Goodbye!')
                    break
                except Exception as e:
                    print(f"Error: {e}")
                    continue




async def main():
    """Main entry point."""
    assistant = OpenAiClient()
    await assistant.run_chat()


if __name__ == "__main__":
    asyncio.run(main())
