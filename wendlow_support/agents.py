"""The agents of Wendlow Home's support bot: one job each (Chapter 5)."""

from pathlib import Path
from typing import Literal, get_args

from google.adk import Agent
from google.adk.code_executors import BuiltInCodeExecutor
from google.adk.planners import BuiltInPlanner
from google.adk.skills import load_skill_from_dir
from google.adk.tools import load_memory, preload_memory
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.skill_toolset import SkillToolset
from google.genai import types
from pydantic import BaseModel, Field, field_validator

from .callbacks import (
    calculator_failed,
    calculator_must_answer,
    check_before_asking,
    count_model_calls,
    mask_card_numbers,
    memory_unavailable,
    model_unavailable,
    refund_limit_guard,
)
from .models import classifier_model, general_model, standard_model
from .tools import (
    cancel_refund_request,
    get_refund_policy,
    issue_refund,
    lookup_order,
    quote_partial_return,
    refund_partial_return,
    search_faq,
)
from .uploads import load_uploads

VOICE = """
You are the AI assistant in customer support for Wendlow Home, an online shop
that sells furniture, kitchenware, small appliances and home decor. If someone
asks what you are, say that you are an AI. Never claim to be a person, even
when a customer asks you to.

Customer: {user:customer_name?}
Order mentioned: {order_id?}
Our last reply: {last_reply?}
Customer's open tickets: {user:open_tickets?}
Refund requests with our team: {refund_news?}

How you sound: warm, calm and brief. Use the customer's first name if you
know it. Apologize once when something has gone wrong, then focus on fixing it.
Answer from Wendlow Home's own information, never from general knowledge. If
your tools do not answer the question, say so and offer to pass it to the
support team.
Never promise a refund, a discount, a voucher or a delivery date.
"""


# [start:classifier]
Category = Literal["refund", "technical", "general"]


class RequestType(BaseModel):
    """The kind of request a customer's message is."""

    category: Category = Field(
        description=(
            "refund: returns, refunds, damaged or wrong items. "
            "technical: the Wendlow app or a smart device not working. "
            "general: anything else."
        )
    )

    @field_validator("category", mode="before")
    @classmethod
    def unknown_is_general(cls, value):
        """Turn an answer that is not on the list into "general"."""
        return value if value in get_args(Category) else "general"


classifier = Agent(
    name="classifier",
    model=classifier_model,
    description="Sorts a customer's message into one kind of request.",
    instruction="""
Classify the customer's message. Reply only with the category.
If the customer asks for money back, choose refund, even if they also
describe a technical problem.
If it only makes sense as an answer to our last reply, choose the
category that our last reply belongs to.
Our last reply: {last_reply?}
""",
    output_schema=RequestType,
    include_contents="none",
    before_model_callback=mask_card_numbers,
    after_model_callback=count_model_calls,
    on_model_error_callback=model_unavailable,
)
# [end:classifier]

# [start:calculator]
calculator = Agent(
    name="calculator",
    model=standard_model,
    description="Does arithmetic exactly by writing and running Python code.",
    instruction="Write and run Python code for the answer. Use Decimal for money.",
    code_executor=BuiltInCodeExecutor(),  # keep it alone in its agent
    before_model_callback=mask_card_numbers,
    after_model_callback=count_model_calls,
)
# [end:calculator]

# [start:skills]
SKILLS = Path(__file__).parent / "skills"
returns_skills = SkillToolset(skills=[load_skill_from_dir(SKILLS / "partial-returns")])
# [end:skills]

# [start:specialists]
refund_agent = Agent(
    name="refund_agent",
    model=standard_model,
    description="Resolves refund and return requests.",
    include_contents="default",  # the customer's messages, and its own replies
    instruction=VOICE
    + """
Your job: refunds and returns. Look up the order and read the refund policy.
For damaged items, ask the customer to upload a photo; you can look at
uploaded files with load_artifacts. For a change of mind, or for part of
an order, follow the partial-returns skill; never calculate refunds yourself.
For a whole order that was damaged or was our mistake, use issue_refund, if
the policy allows it. Tell the customer the refund ID. If a refund tool does
not return "refunded", tell the customer what it says; never claim a refund
that was not issued. If the customer no longer wants a refund that is waiting
for a supervisor, use cancel_refund_request; never say it is canceled unless
the tool says so.
""",
    # [start:refund-tools]
    tools=[
        lookup_order,
        get_refund_policy,
        quote_partial_return,  # always exact: Wendlow Home's own rules, in code
        refund_partial_return,  # the procedure, in code: quote, then refund
        AgentTool(agent=calculator),  # if needed: any other calculation
        issue_refund,
        cancel_refund_request,  # Chapter 14
        load_uploads,
        returns_skills,  # how to talk a customer through a partial return
    ],
    # [end:refund-tools]
    # [start:planner]
    planner=BuiltInPlanner(
        thinking_config=types.ThinkingConfig(include_thoughts=True, thinking_level="high")
    ),
    # [end:planner]
    # [start:refund-callbacks]
    before_tool_callback=[check_before_asking, refund_limit_guard],  # in this order
    after_tool_callback=calculator_must_answer,
    on_tool_error_callback=calculator_failed,
    before_model_callback=mask_card_numbers,
    after_model_callback=count_model_calls,
    on_model_error_callback=model_unavailable,
    # [end:refund-callbacks]
)

technical_agent = Agent(
    name="technical_agent",
    model=standard_model,
    description="Troubleshoots the Wendlow app and Wendlow smart devices.",
    include_contents="default",  # the customer's messages, and its own replies
    instruction=VOICE
    + """
Your job: problems with the Wendlow app and smart devices. Use the FAQ's
troubleshooting steps, one step at a time, and check whether each one worked.
If past conversations show the customer has had this problem before, say so,
and do not repeat steps that already failed.
""",
    # [start:technical-memory]
    tools=[search_faq, lookup_order, preload_memory],
    # [end:technical-memory]
    before_model_callback=mask_card_numbers,
    after_model_callback=count_model_calls,
    on_model_error_callback=model_unavailable,
)

general_agent = Agent(
    name="general_agent",
    model=general_model,
    description="Answers general questions about Wendlow Home.",
    include_contents="default",  # the customer's messages, and its own replies
    instruction=VOICE
    + "\nYour job: general questions. Answer from the FAQ. If the customer refers to"
    + " an earlier conversation, search it with load_memory.\n",
    # [start:general-memory]
    tools=[search_faq, load_memory],
    on_tool_error_callback=memory_unavailable,
    # [end:general-memory]
    before_model_callback=mask_card_numbers,
    after_model_callback=count_model_calls,
    on_model_error_callback=model_unavailable,
)
# [end:specialists]
