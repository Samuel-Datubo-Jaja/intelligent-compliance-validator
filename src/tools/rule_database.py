"""Regulatory compliance rules database."""

import json
from pathlib import Path
from typing import Optional

from src.models.transaction import Transaction
from src.models.compliance import RegulatoryFramework
from src.utils.logging import logger


class RuleDatabase:
    """Database of regulatory compliance rules."""
    
    def __init__(self, rules_file: str = "data/compliance_rules.json"):
        """Initialize rules database."""
        self.rules_file = Path(rules_file)
        self.rules: dict = {}
        self._load_rules()
    
    def _load_rules(self) -> None:
        """Load rules from JSON file."""
        if not self.rules_file.exists():
            self._create_default_rules()
        
        with open(self.rules_file, 'r') as f:
            self.rules = json.load(f)
        
        logger.info(f"Loaded {len(self.rules)} compliance rule categories")
    
    def _create_default_rules(self) -> None:
        """Create default compliance rules."""
        import os
        os.makedirs("data", exist_ok=True)
        
        default_rules = {
            "BSA_CTR": {
                "name": "Bank Secrecy Act - Currency Transaction Report",
                "framework": "BSA",
                "description": "Transactions over $10,000 require CTR filing within 15 days",
                "trigger_conditions": {
                    "amount_threshold": 10000,
                    "currency": "USD"
                },
                "required_actions": [
                    "File CTR (FinCEN Form 112) within 15 days",
                    "Verify customer identification",
                    "Maintain records for 5 years"
                ],
                "severity": "mandatory"
            },
            "BSA_SAR": {
                "name": "Bank Secrecy Act - Suspicious Activity Report",
                "framework": "BSA",
                "description": "Suspicious transactions require SAR filing",
                "trigger_conditions": {
                    "suspicious_patterns": True,
                    "amount_threshold": 5000
                },
                "required_actions": [
                    "File SAR (FinCEN Form 111) within 30 days",
                    "Do NOT notify customer",
                    "Maintain confidentiality"
                ],
                "severity": "mandatory"
            },
            "OFAC_SCREENING": {
                "name": "OFAC Sanctions Screening",
                "framework": "OFAC",
                "description": "All parties must be screened against OFAC lists",
                "trigger_conditions": {
                    "all_transactions": True
                },
                "required_actions": [
                    "Screen sender against OFAC SDN list",
                    "Screen receiver against OFAC SDN list",
                    "Block and report if match found",
                    "Maintain screening records"
                ],
                "severity": "mandatory"
            },
            "PATRIOT_ACT_314A": {
                "name": "USA PATRIOT Act Section 314(a)",
                "framework": "PATRIOT_ACT",
                "description": "Information sharing for law enforcement",
                "trigger_conditions": {
                    "law_enforcement_request": True
                },
                "required_actions": [
                    "Search records within 14 days",
                    "Report positive matches to FinCEN",
                    "Maintain confidentiality"
                ],
                "severity": "mandatory"
            },
            "HIGH_RISK_JURISDICTION": {
                "name": "High-Risk Jurisdiction Enhanced Due Diligence",
                "framework": "AML",
                "description": "Enhanced scrutiny for high-risk countries",
                "trigger_conditions": {
                    "high_risk_countries": [
                        "Syria", "Iran", "North Korea", "Cuba"
                    ]
                },
                "required_actions": [
                    "Enhanced due diligence on customer",
                    "Senior management approval required",
                    "Ongoing monitoring",
                    "Source of funds verification"
                ],
                "severity": "high"
            },
            "CROSS_BORDER": {
                "name": "Cross-Border Transaction Reporting",
                "framework": "FINCEN",
                "description": "International transfers require additional reporting",
                "trigger_conditions": {
                    "international": True,
                    "amount_threshold": 3000
                },
                "required_actions": [
                    "Record beneficiary bank information",
                    "Transmittal of Funds Travel Rule compliance",
                    "Enhanced recordkeeping"
                ],
                "severity": "medium"
            }
        }
        
        with open(self.rules_file, 'w') as f:
            json.dump(default_rules, f, indent=2)
        
        logger.info(f"Created default rules at {self.rules_file}")
        self.rules = default_rules
    
    def evaluate_transaction(self, transaction: Transaction) -> dict:
        """
        Evaluate which rules apply to a transaction.
        
        Args:
            transaction: Transaction to evaluate
        
        Returns:
            Dictionary of applicable rules and required actions
        """
        logger.info(f"Evaluating compliance rules for transaction {transaction.id}")
        
        applicable_rules = []
        required_actions = []
        triggered_frameworks = set()
        
        # Check BSA CTR
        if transaction.amount >= self.rules["BSA_CTR"]["trigger_conditions"]["amount_threshold"]:
            applicable_rules.append("BSA_CTR")
            required_actions.extend(self.rules["BSA_CTR"]["required_actions"])
            triggered_frameworks.add(RegulatoryFramework.BSA)
        
        # OFAC always applies
        applicable_rules.append("OFAC_SCREENING")
        required_actions.extend(self.rules["OFAC_SCREENING"]["required_actions"])
        triggered_frameworks.add(RegulatoryFramework.OFAC)
        
        # Check high-risk jurisdiction
        high_risk_countries = self.rules["HIGH_RISK_JURISDICTION"]["trigger_conditions"]["high_risk_countries"]
        if (transaction.sender.country in high_risk_countries or 
            transaction.receiver.country in high_risk_countries):
            applicable_rules.append("HIGH_RISK_JURISDICTION")
            required_actions.extend(self.rules["HIGH_RISK_JURISDICTION"]["required_actions"])
            triggered_frameworks.add(RegulatoryFramework.AML)
        
        # Check cross-border
        if transaction.is_international and transaction.amount >= 3000:
            applicable_rules.append("CROSS_BORDER")
            required_actions.extend(self.rules["CROSS_BORDER"]["required_actions"])
            triggered_frameworks.add(RegulatoryFramework.FINCEN)
        
        # Determine severity
        severity_map = {"mandatory": 3, "high": 2, "medium": 1, "low": 0}
        max_severity = max(
            severity_map.get(self.rules[rule]["severity"], 0)
            for rule in applicable_rules
        ) if applicable_rules else 0
        
        result = {
            "applicable_rules": applicable_rules,
            "triggered_frameworks": [f.value for f in triggered_frameworks],
            "required_actions": list(set(required_actions)),  # Deduplicate
            "rule_count": len(applicable_rules),
            "max_severity": max_severity,
            "rule_details": {
                rule: self.rules[rule] for rule in applicable_rules
            }
        }
        
        logger.info(
            f"Transaction {transaction.id} triggered {len(applicable_rules)} rules: "
            f"{', '.join(applicable_rules)}"
        )
        
        return result


# Global instance
rule_db = RuleDatabase()


# Function callable by agents
def query_compliance_rules(transaction_dict: dict) -> dict:
    """
    Query which compliance rules apply to a transaction.
    
    This function is exposed to agents via function calling.
    
    Args:
        transaction_dict: Transaction data as dictionary
    
    Returns:
        Applicable rules and required actions
    """
    # Simplified for MCP - in production you'd deserialize properly
    result = {
        "applicable_rules": [],
        "required_actions": []
    }
    
    amount = transaction_dict.get("amount", 0)
    
    if amount >= 10000:
        result["applicable_rules"].append("BSA_CTR")
        result["required_actions"].append("File Currency Transaction Report within 15 days")
    
    result["applicable_rules"].append("OFAC_SCREENING")
    result["required_actions"].append("Screen all parties against OFAC sanctions list")
    
    return result