def calculate_investor_profile(answers):
    """
    Calculate investor profile based on 15 answers (0-3 scale).
    Weights are assigned to reflect financial, knowledge, risk, capacity, objectives, and preferences.
    """
    weights = {
        0: 0.1,  # Age
        1: 0.15, # Income
        2: 0.15, # Investment Horizon
        3: 0.1,  # Knowledge
        4: 0.1,  # Experience
        5: 0.15, # Reaction to Loss
        6: 0.15, # Attitude
        7: 0.15, # Preferred Portfolio
        8: 0.05, # Income Stability
        9: 0.05, # Emergency Fund
        10: 0.1, # Essential Goal
        11: 0.1, # Expected Return
        12: 0.05, # Risky Sectors
        13: 0.03, # Sustainability
        14: 0.03, # Monitoring Frequency
    }

    risk_score = sum((answer + 1) * weights[i] * (5 <= i <= 7 and 1.5 or 1) for i, answer in enumerate(answers))
    return_expectation = sum((answer + 1) * weights[i] * (i == 11 and 2 or 1) for i, answer in enumerate(answers))

    risk_score = min(risk_score, 1)
    return_expectation = min(return_expectation, 0.6)  # Cap at 15% max

    if risk_score <= 0.3:
        profile = {
            "name": "Conservador",
            "risk": "Baixo",
            "returnRange": "4-6%",
            "allocation": "70% Renda Fixa (Tesouro Selic), 20% CDB, 10% Ações Defensivas",
            "expectedReturn": f"{(return_expectation * 15):.1f}%"
        }
    elif risk_score <= 0.5:
        profile = {
            "name": "Moderado",
            "risk": "Médio",
            "returnRange": "7-9%",
            "allocation": "50% Renda Fixa (Tesouro IPCA+), 30% Ações, 20% FIIs",
            "expectedReturn": f"{(return_expectation * 15):.1f}%"
        }
    elif risk_score <= 0.7:
        profile = {
            "name": "Arrojado",
            "risk": "Alto",
            "returnRange": "10-12%",
            "allocation": "30% Renda Fixa, 40% Ações, 20% FIIs, 10% Small Caps",
            "expectedReturn": f"{(return_expectation * 15):.1f}%"
        }
    else:
        profile = {
            "name": "Agressivo",
            "risk": "Muito Alto",
            "returnRange": "13%+",
            "allocation": "20% Renda Fixa, 40% Ações, 20% Cripto, 20% Venture Capital",
            "expectedReturn": f"{(return_expectation * 15):.1f}%"
        }

    return profile