from enum import Enum

class Status(str, Enum):
    SUCCEED = "succeed"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"
    ERR = "err"