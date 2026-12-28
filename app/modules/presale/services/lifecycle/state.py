"""只描述工单流程允许的边。业务前置条件、授权、审计由各命令和事务层执行。"""

from app.core.state_machine.base import StateMachine
from app.core.state_machine.decorators import transition


class PresaleFlowMachine(StateMachine):
    @transition("NEW", "ANALYZED")
    def intake(self, *_):
        pass

    @transition("ANALYZED", "CONFIRMED")
    def confirm(self, *_):
        pass

    @transition("CONFIRMED", "PLANNED")
    def plan(self, *_):
        pass

    @transition("PLANNED", "COSTED")
    def cost(self, *_):
        pass

    @transition("COSTED", "REVIEW")
    def submit_engineering(self, *_):
        pass

    @transition("REVIEW", "ENGINEERED")
    def approve_engineering(self, *_):
        pass

    @transition("REVIEW", "PLANNED")
    def return_to_planning(self, *_):
        pass

    @transition("ENGINEERED", "QUOTED")
    def create_quote(self, *_):
        pass

    @transition("QUOTED", "QUOTE_REVIEW")
    def margin_review(self, *_):
        pass

    @transition("QUOTE_REVIEW", "CONTRACT")
    def create_contract(self, *_):
        pass

    @transition("CONTRACT", "CONTRACT_REVIEW")
    def contract_review(self, *_):
        pass

    @transition("CONTRACT_REVIEW", "SIGNED")
    def register_signed(self, *_):
        pass

    @transition("SIGNED", "HANDED_OVER")
    def assign_project(self, *_):
        pass

    @transition("HANDED_OVER", "CLOSED")
    def knowledge_return(self, *_):
        pass

    @transition("CONTRACT_REVIEW", "CONTRACT")
    def correct_contract(self, *_):
        pass

    @transition("QUOTE_REVIEW", "PLANNED")
    def correct_price(self, *_):
        pass

    @transition("QUOTED", "PLANNED")
    def change_quote(self, *_):
        pass

    @transition("COSTED", "PLANNED")
    def edit_price(self, *_):
        pass

    @transition("ENGINEERED", "PLANNED")
    def revise_solution(self, *_):
        pass

    @transition("PLANNED", "CONFIRMED")
    def change_module(self, *_):
        pass

    @transition("CONFIRMED", "ANALYZED")
    def change_requirements(self, *_):
        pass
