import sys

from app.core.qa import answer_question, qa_to_dict


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "研发费用或差旅结束后多久要提交报销？"
    print(qa_to_dict(answer_question(question)))
