"""Question pipeline.

    uv run python main.py [--strict]

Hyperparameters live in hyperparams.py. This file wires the graph.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # hyperparams.py is in the project root

from langgraph.graph import END, START, StateGraph

import hyperparams
from pipeline.app import cli
from pipeline.cached import step
from pipeline.evaluate import evaluate_question, score_run
from pipeline.graph import QuestionOutput, QuestionState, RunState, compile_graph, fan_out, list_mails
from pipeline.handoff import handoff
from pipeline.nodes.answer import answer_question
from pipeline.nodes.check import check_answer
from pipeline.nodes.parse import parse_mail
from pipeline.nodes.policy import find_policy


def question_graph(cfg, evaluate=False):
    """One question mail: parse -> policy -> answer -> check -> handoff [-> evaluate].
    A step reads the output of the step before it; its name is its hyperparameter section."""
    g = StateGraph(QuestionState, output_schema=QuestionOutput)
    g.add_node(step("parse", parse_mail, cfg.parse))  # who asked, and what (no LLM)
    g.add_node(step("policy", find_policy, cfg.policy))  # the customer's policy (no LLM)
    g.add_node(step("answer", answer_question, cfg.answer))  # covered? which clauses, the draft reply
    g.add_node(step("check", check_answer, cfg.check))  # only the policy's own clauses? (no LLM)
    g.add_node("handoff", handoff)  # to the run service
    g.add_edge(START, "parse")
    g.add_edge("parse", "policy")
    g.add_edge("policy", "answer")
    g.add_edge("answer", "check")
    g.add_edge("check", "handoff")
    if evaluate:  # development only: compare with the answer file next to the mail
        g.add_node("evaluate", evaluate_question)
        g.add_edge("handoff", "evaluate")
        g.add_edge("evaluate", END)
    else:
        g.add_edge("handoff", END)
    return compile_graph(g, cfg)


def build_graph(cfg, evaluate=False):
    """The whole run: find the mails, then one parallel branch per mail [-> score].
    evaluate=True for development runs (CLI); the Docker server never sets it."""
    g = StateGraph(RunState)
    g.add_node("discover", list_mails)
    g.add_node("process_question", question_graph(cfg, evaluate))
    g.add_edge(START, "discover")
    g.add_conditional_edges("discover", fan_out, ["process_question"])
    if evaluate:  # development only: accuracy per key over the whole run
        g.add_node("score", score_run)
        g.add_edge("process_question", "score")
        g.add_edge("score", END)
    else:
        g.add_edge("process_question", END)
    return g.compile()


def main(argv=None):
    return cli(build_graph, hyperparams, argv)


if __name__ == "__main__":
    raise SystemExit(main())
