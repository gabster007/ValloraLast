from enum import Enum


class UserRole(str, Enum):
    ADMIN = 'admin'
    ANALYST = 'analyst'
    USER = 'user'


class StatementType(str, Enum):
    BPA = 'BPA'
    BPP = 'BPP'
    DRE = 'DRE'
    DFC = 'DFC'
    DVA = 'DVA'


class ValuationModel(str, Enum):
    DCF_FCFF = 'dcf_fcff'
    DCF_FCFE = 'dcf_fcfe'
