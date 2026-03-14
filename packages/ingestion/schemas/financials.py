import pandera as pa
from pandera import Column, DataFrameSchema

financial_statement_schema = DataFrameSchema(
    {
        'company_symbol': Column(str, nullable=False),
        'statement_type': Column(str, nullable=False),
        'fiscal_year': Column(int, nullable=False),
        'line_code': Column(str, nullable=False),
        'line_name': Column(str, nullable=False),
        'value': Column(float, nullable=False),
        'currency': Column(str, nullable=False),
    },
    strict=False,
)
