"""Generate reproducible synthetic Eedi-style diagnostic MCQ bank and response logs.

Outputs:
  - data/sample_eedi_mini.csv
  - data/sample_student_responses.csv

Usage:
  python backend/scripts/generate_dataset.py
"""

from __future__ import annotations

import csv
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
QUESTIONS_OUT = DATA_DIR / "sample_eedi_mini.csv"
RESPONSES_OUT = DATA_DIR / "sample_student_responses.csv"

# Shared misconception catalog (id -> metadata)
MISCONCEPTIONS: dict[str, dict[str, str]] = {
    "M-FRAC-ADD-DENOM": {
        "name": "Adds numerators and denominators straight across",
        "category": "Fractions",
        "remediation": "Find a common denominator before adding or subtracting fractions; denominators name the slice size and stay fixed when combining.",
    },
    "M-FRAC-KEEP-DENOM": {
        "name": "Copies larger denominator without scaling numerator",
        "category": "Fractions",
        "remediation": "Multiply both numerator and denominator by the same factor to create equivalent fractions before combining.",
    },
    "M-FRAC-INV-FIRST": {
        "name": "Inverts the dividend instead of the divisor",
        "category": "Fractions",
        "remediation": "Keep the first fraction, change division to multiplication, and flip only the second fraction.",
    },
    "M-FRAC-CROSS-CANCEL": {
        "name": "Divides numerators and denominators directly",
        "category": "Fractions",
        "remediation": "When dividing fractions, rewrite as multiplying by the reciprocal (a/b ÷ c/d = a/b × d/c).",
    },
    "M-DEC-LENGTH": {
        "name": "Treats longer decimal as larger (whole-number bias)",
        "category": "Decimals",
        "remediation": "Align decimal points vertically and pad trailing zeros (e.g., 0.6 = 0.600) before comparing place by place.",
    },
    "M-DEC-PLACE": {
        "name": "Confuses tenths and hundredths place value",
        "category": "Decimals",
        "remediation": "Read digits left-to-right from the decimal point: first is tenths, second is hundredths, third is thousandths.",
    },
    "M-ALG-DIST-PARTIAL": {
        "name": "Distributes only to the first term inside parentheses",
        "category": "Algebra",
        "remediation": "Draw arrows from the outside factor to every term inside the brackets and multiply each one.",
    },
    "M-ALG-DIST-SIGN": {
        "name": "Drops negative sign when distributing",
        "category": "Algebra",
        "remediation": "Include the sign attached to each term when multiplying: negative × negative gives positive.",
    },
    "M-ALG-OP-SAME": {
        "name": "Applies the same operation instead of the inverse",
        "category": "Algebra",
        "remediation": "To isolate the variable, undo additions with subtractions and multiplications with divisions on both sides.",
    },
    "M-ALG-ORDER-INV": {
        "name": "Undoes multiplication before addition/subtraction",
        "category": "Algebra",
        "remediation": "In two-step equations ax + b = c, undo the constant (+b) first, then divide by the coefficient a.",
    },
    "M-ALG-MERGE-UNLIKE": {
        "name": "Combines variable and constant terms into one term",
        "category": "Algebra",
        "remediation": "Only add or subtract terms with identical variable parts and powers; constants stay separate.",
    },
    "M-ALG-ADD-POWERS": {
        "name": "Adds exponents when adding like terms",
        "category": "Algebra",
        "remediation": "Adding like terms changes only the coefficient (2x + 3x = 5x); exponents change only when multiplying.",
    },
    "M-PCT-ADD-FIXED": {
        "name": "Adds/subtracts percentage as a flat number",
        "category": "Percentages",
        "remediation": "Convert the percentage to a decimal multiplier first (e.g., 20% of 50 = 0.20 × 50), then add or subtract.",
    },
    "M-PCT-OFF-NEW": {
        "name": "Applies reverse percentage directly to the final value",
        "category": "Percentages",
        "remediation": "After a 20% increase, the new value is 120% of the original — divide by 1.20 rather than subtracting 20%.",
    },
    "M-PCT-BASE-SWAP": {
        "name": "Divides by the new value instead of the original base",
        "category": "Percentages",
        "remediation": "Percentage change is always (change ÷ original value) × 100.",
    },
    "M-RAT-ADDITIVE": {
        "name": "Uses additive instead of multiplicative scaling",
        "category": "Ratios",
        "remediation": "Scale every part of a ratio by the same multiplication factor, never by adding the same amount.",
    },
    "M-RAT-PART-WHOLE": {
        "name": "Confuses part-to-part ratio with part-to-whole fraction",
        "category": "Ratios",
        "remediation": "To find one share of a ratio a:b, first sum the total parts (a + b) before dividing the whole amount.",
    },
    "M-NUM-NEG-SIGN": {
        "name": "Misapplies sign rules for negative numbers",
        "category": "Negative Numbers",
        "remediation": "Use a number line for addition/subtraction; remember subtracting a negative moves right (adds a positive).",
    },
    "M-NUM-NEG-MAG": {
        "name": "Adds magnitudes and keeps wrong sign",
        "category": "Negative Numbers",
        "remediation": "Compare distances from zero: subtract smaller magnitude from larger and keep the sign of the larger magnitude.",
    },
    "M-NUM-LEFT-RIGHT": {
        "name": "Evaluates expression strictly left-to-right",
        "category": "Order of Operations",
        "remediation": "Follow BIDMAS/PEMDAS: Brackets, Indices/Exponents, Division & Multiplication, then Addition & Subtraction.",
    },
    "M-NUM-ADD-BEFORE-MUL": {
        "name": "Performs addition before multiplication or powers",
        "category": "Order of Operations",
        "remediation": "Complete exponents and multiplication/division before evaluating addition or subtraction.",
    },
    "M-GEO-AREA-PERIM": {
        "name": "Confuses area formula with perimeter formula",
        "category": "Geometry",
        "remediation": "Perimeter measures distance around the boundary (sum of sides); area measures inside space (e.g., length × width).",
    },
    "M-GEO-HALF-FORGOT": {
        "name": "Omits factor of 1/2 in triangle area",
        "category": "Geometry",
        "remediation": "A triangle is half of a rectangle with the same base and height: Area = ½ × base × height.",
    },
}


def _m(misc_id: str) -> dict[str, str]:
    meta = MISCONCEPTIONS[misc_id]
    return {
        "misconception_id": misc_id,
        "name": meta["name"],
        "category": meta["category"],
        "remediation": meta["remediation"],
    }


def build_question_bank() -> list[dict[str, Any]]:
    """Return 48 verified diagnostic MCQs across 4 subjects and 12 concepts."""
    raw = [
        # --- Fractions: Addition & Subtraction ---
        ("Q001", "Fractions & Decimals", "C-FRAC-ADD", "Adding & Subtracting Fractions",
         "What is 1/2 + 1/4?", "3/4", "2/6", "2/4", "1/6", "A", -1.1, 1.25,
         {"B": "M-FRAC-ADD-DENOM", "C": "M-FRAC-KEEP-DENOM", "D": "M-FRAC-ADD-DENOM"},
         "Convert 1/2 to 2/4, then add 2/4 + 1/4 = 3/4."),
        ("Q002", "Fractions & Decimals", "C-FRAC-ADD", "Adding & Subtracting Fractions",
         "Calculate 2/3 + 1/5.", "3/8", "13/15", "3/15", "11/15", "B", -0.1, 1.45,
         {"A": "M-FRAC-ADD-DENOM", "C": "M-FRAC-KEEP-DENOM", "D": "M-FRAC-KEEP-DENOM"},
         "Common denominator is 15: 10/15 + 3/15 = 13/15."),
        ("Q003", "Fractions & Decimals", "C-FRAC-ADD", "Adding & Subtracting Fractions",
         "What is 5/6 - 1/3?", "4/3", "4/6", "1/2", "3/6", "C", 0.3, 1.35,
         {"A": "M-FRAC-ADD-DENOM", "B": "M-FRAC-KEEP-DENOM", "D": "M-FRAC-KEEP-DENOM"},
         "Rewrite 1/3 as 2/6. Then 5/6 - 2/6 = 3/6 = 1/2."),
        ("Q004", "Fractions & Decimals", "C-FRAC-ADD", "Adding & Subtracting Fractions",
         "Evaluate 3/4 + 2/5.", "5/9", "5/20", "17/20", "23/20", "D", 0.9, 1.40,
         {"A": "M-FRAC-ADD-DENOM", "B": "M-FRAC-KEEP-DENOM", "C": "M-FRAC-KEEP-DENOM"},
         "Common denominator is 20: 15/20 + 8/20 = 23/20 (1 and 3/20)."),

        # --- Fractions: Multiplication & Division ---
        ("Q005", "Fractions & Decimals", "C-FRAC-DIV", "Multiplying & Dividing Fractions",
         "What is 2/3 × 3/5?", "2/5", "6/8", "10/9", "5/8", "A", -0.7, 1.20,
         {"B": "M-FRAC-ADD-DENOM", "C": "M-FRAC-INV-FIRST", "D": "M-FRAC-ADD-DENOM"},
         "Multiply numerators and denominators: (2×3)/(3×5) = 6/15 = 2/5."),
        ("Q006", "Fractions & Decimals", "C-FRAC-DIV", "Multiplying & Dividing Fractions",
         "Calculate 1/2 ÷ 1/4.", "1/8", "2", "1/2", "1/6", "B", 0.2, 1.55,
         {"A": "M-FRAC-CROSS-CANCEL", "C": "M-FRAC-INV-FIRST", "D": "M-FRAC-ADD-DENOM"},
         "Flip the second fraction and multiply: 1/2 × 4/1 = 4/2 = 2."),
        ("Q007", "Fractions & Decimals", "C-FRAC-DIV", "Multiplying & Dividing Fractions",
         "What is 3/4 ÷ 2/3?", "1/2", "8/9", "9/8", "6/12", "C", 0.8, 1.50,
         {"A": "M-FRAC-CROSS-CANCEL", "B": "M-FRAC-INV-FIRST", "D": "M-FRAC-CROSS-CANCEL"},
         "Multiply by the reciprocal: 3/4 × 3/2 = 9/8."),
        ("Q008", "Fractions & Decimals", "C-FRAC-DIV", "Multiplying & Dividing Fractions",
         "Evaluate 4/5 ÷ 2.", "8/5", "2/10", "5/8", "2/5", "D", 0.0, 1.30,
         {"A": "M-FRAC-CROSS-CANCEL", "B": "M-FRAC-INV-FIRST", "C": "M-FRAC-INV-FIRST"},
         "Rewrite 2 as 2/1 and flip it: 4/5 × 1/2 = 4/10 = 2/5."),

        # --- Decimals: Ordering & Place Value ---
        ("Q009", "Fractions & Decimals", "C-DEC-ORD", "Ordering & Comparing Decimals",
         "Which decimal is the largest?", "0.7", "0.69", "0.599", "0.089", "A", -1.2, 1.35,
         {"B": "M-DEC-LENGTH", "C": "M-DEC-LENGTH", "D": "M-DEC-PLACE"},
         "Write with 3 decimal places: 0.700, 0.690, 0.599, 0.089. Clearly 0.700 is largest."),
        ("Q010", "Fractions & Decimals", "C-DEC-ORD", "Ordering & Comparing Decimals",
         "Which number lies halfway between 0.2 and 0.3?", "0.205", "0.25", "0.5", "0.025", "B", -0.5, 1.25,
         {"A": "M-DEC-PLACE", "C": "M-DEC-LENGTH", "D": "M-DEC-PLACE"},
         "0.2 = 0.20 and 0.3 = 0.30, so halfway is 0.25."),
        ("Q011", "Fractions & Decimals", "C-DEC-ORD", "Ordering & Comparing Decimals",
         "Which decimal is the smallest?", "0.4", "0.19", "0.095", "0.105", "C", -0.3, 1.40,
         {"A": "M-DEC-PLACE", "B": "M-DEC-LENGTH", "D": "M-DEC-LENGTH"},
         "Align decimal places: 0.400, 0.190, 0.095, 0.105. Smallest is 0.095."),
        ("Q012", "Fractions & Decimals", "C-DEC-ORD", "Ordering & Comparing Decimals",
         "Order from smallest to largest: 0.305, 0.35, 0.3.", "0.35, 0.305, 0.3", "0.305, 0.3, 0.35", "0.35, 0.3, 0.305", "0.3, 0.305, 0.35", "D", 0.4, 1.45,
         {"A": "M-DEC-LENGTH", "B": "M-DEC-PLACE", "C": "M-DEC-LENGTH"},
         "Pad zeros: 0.300 < 0.305 < 0.350."),

        # --- Algebra: Distributive Property ---
        ("Q013", "Algebra & Equations", "C-ALG-DIST", "Distributive Property & Expanding",
         "Expand 3(x + 4).", "3x + 12", "3x + 4", "3x + 7", "x + 12", "A", -0.9, 1.40,
         {"B": "M-ALG-DIST-PARTIAL", "C": "M-ALG-DIST-PARTIAL", "D": "M-ALG-DIST-PARTIAL"},
         "Multiply both terms inside brackets by 3: 3·x + 3·4 = 3x + 12."),
        ("Q014", "Algebra & Equations", "C-ALG-DIST", "Distributive Property & Expanding",
         "Expand 5(2y - 3).", "10y - 3", "10y - 15", "7y - 15", "10y + 15", "B", -0.2, 1.50,
         {"A": "M-ALG-DIST-PARTIAL", "C": "M-ALG-DIST-PARTIAL", "D": "M-ALG-DIST-SIGN"},
         "5 × 2y = 10y and 5 × (-3) = -15, giving 10y - 15."),
        ("Q015", "Algebra & Equations", "C-ALG-DIST", "Distributive Property & Expanding",
         "Expand -2(x - 5).", "-2x - 10", "-2x - 5", "-2x + 10", "2x - 10", "C", 0.6, 1.60,
         {"A": "M-ALG-DIST-SIGN", "B": "M-ALG-DIST-PARTIAL", "D": "M-ALG-DIST-SIGN"},
         "(-2)×x = -2x and (-2)×(-5) = +10, so -2x + 10."),
        ("Q016", "Algebra & Equations", "C-ALG-DIST", "Distributive Property & Expanding",
         "Simplify 4(x + 2) - 3(x - 1).", "x + 5", "x + 7", "7x + 11", "x + 11", "D", 1.2, 1.55,
         {"A": "M-ALG-DIST-SIGN", "B": "M-ALG-DIST-PARTIAL", "C": "M-ALG-DIST-SIGN"},
         "Expand to 4x + 8 - 3x + 3, then combine like terms to get x + 11."),

        # --- Algebra: Linear Equations ---
        ("Q017", "Algebra & Equations", "C-ALG-LIN", "Solving Linear Equations",
         "Solve for x: x + 7 = 15.", "8", "22", "-8", "105", "A", -1.4, 1.15,
         {"B": "M-ALG-OP-SAME", "C": "M-NUM-NEG-SIGN", "D": "M-ALG-OP-SAME"},
         "Subtract 7 from both sides: x = 15 - 7 = 8."),
        ("Q018", "Algebra & Equations", "C-ALG-LIN", "Solving Linear Equations",
         "Solve for x: 2x + 5 = 17.", "11", "6", "3.5", "24", "B", -0.3, 1.50,
         {"A": "M-ALG-OP-SAME", "C": "M-ALG-ORDER-INV", "D": "M-ALG-OP-SAME"},
         "Subtract 5 first (2x = 12), then divide by 2: x = 6."),
        ("Q019", "Algebra & Equations", "C-ALG-LIN", "Solving Linear Equations",
         "Solve for x: 3x - 4 = 11.", "2.33", "7/3", "5", "45", "C", 0.2, 1.45,
         {"A": "M-ALG-OP-SAME", "B": "M-ALG-ORDER-INV", "D": "M-ALG-OP-SAME"},
         "Add 4 to both sides (3x = 15), then divide by 3: x = 5."),
        ("Q020", "Algebra & Equations", "C-ALG-LIN", "Solving Linear Equations",
         "Solve for x: 4x - 3 = 2x + 9.", "3", "2", "1", "6", "D", 1.0, 1.55,
         {"A": "M-ALG-OP-SAME", "B": "M-ALG-ORDER-INV", "C": "M-ALG-OP-SAME"},
         "Subtract 2x from both sides (2x - 3 = 9), add 3 (2x = 12), divide by 2: x = 6."),

        # --- Algebra: Combining Like Terms ---
        ("Q021", "Algebra & Equations", "C-ALG-LIKE", "Combining Like Terms",
         "Simplify 3x + 5x.", "8x", "8x²", "15x", "8 + x", "A", -1.3, 1.25,
         {"B": "M-ALG-ADD-POWERS", "C": "M-ALG-MERGE-UNLIKE", "D": "M-ALG-MERGE-UNLIKE"},
         "Both terms share variable x, so add the coefficients: (3+5)x = 8x."),
        ("Q022", "Algebra & Equations", "C-ALG-LIKE", "Combining Like Terms",
         "Simplify 4x + 3 + 2x.", "9x", "6x + 3", "6x² + 3", "9 + x", "B", -0.6, 1.40,
         {"A": "M-ALG-MERGE-UNLIKE", "C": "M-ALG-ADD-POWERS", "D": "M-ALG-MERGE-UNLIKE"},
         "Combine the x-terms (4x + 2x = 6x) and leave the constant 3 separate: 6x + 3."),
        ("Q023", "Algebra & Equations", "C-ALG-LIKE", "Combining Like Terms",
         "Simplify 2x² + 3x + 4x² - x.", "8x³", "6x⁴ + 2x", "6x² + 2x", "6x² + 4x", "C", 0.5, 1.55,
         {"A": "M-ALG-MERGE-UNLIKE", "B": "M-ALG-ADD-POWERS", "D": "M-NUM-NEG-SIGN"},
         "Group x² terms (2x²+4x² = 6x²) and x terms (3x-x = 2x): 6x² + 2x."),
        ("Q024", "Algebra & Equations", "C-ALG-LIKE", "Combining Like Terms",
         "Simplify 5a - 2b - 3a + 7b.", "7a + 5b", "2a - 9b", "2a + 9b", "2a + 5b", "D", 0.8, 1.45,
         {"A": "M-ALG-MERGE-UNLIKE", "B": "M-NUM-NEG-SIGN", "C": "M-NUM-NEG-SIGN"},
         "(5a - 3a) + (-2b + 7b) = 2a + 5b."),

        # --- Ratios & Percentages: Percentage Change ---
        ("Q025", "Ratios & Percentages", "C-PCT-CHG", "Percentage Increase & Decrease",
         "Increase 50 by 20%.", "60", "70", "52", "10", "A", -0.8, 1.35,
         {"B": "M-PCT-ADD-FIXED", "C": "M-PCT-ADD-FIXED", "D": "M-PCT-BASE-SWAP"},
         "20% of 50 is 10. Adding to 50 gives 50 + 10 = 60."),
        ("Q026", "Ratios & Percentages", "C-PCT-CHG", "Percentage Increase & Decrease",
         "A shirt costs $80 and is reduced by 25%. What is the sale price?", "$55", "$60", "$20", "$65", "B", -0.2, 1.40,
         {"A": "M-PCT-ADD-FIXED", "C": "M-PCT-BASE-SWAP", "D": "M-PCT-ADD-FIXED"},
         "25% of 80 is 20. Subtracting gives $80 - $20 = $60."),
        ("Q027", "Ratios & Percentages", "C-PCT-CHG", "Percentage Increase & Decrease",
         "A value rises from 40 to 50. What is the percentage increase?", "10%", "20%", "25%", "125%", "C", 0.6, 1.55,
         {"A": "M-PCT-ADD-FIXED", "B": "M-PCT-BASE-SWAP", "D": "M-PCT-OFF-NEW"},
         "Increase is 10. Divide by the original value 40: (10/40) × 100 = 25%."),
        ("Q028", "Ratios & Percentages", "C-PCT-CHG", "Percentage Increase & Decrease",
         "A price increases by 10% and then decreases by 10%. Compared to the start, it is:", "The same", "10% lower", "1% higher", "1% lower", "D", 1.3, 1.60,
         {"A": "M-PCT-ADD-FIXED", "B": "M-PCT-BASE-SWAP", "C": "M-PCT-OFF-NEW"},
         "Start with 100 → 110 → 110 × 0.9 = 99, which is 1% lower."),

        # --- Ratios & Percentages: Reverse Percentages ---
        ("Q029", "Ratios & Percentages", "C-PCT-REV", "Reverse Percentages",
         "After a 20% increase, a book costs $60. What was its original price?", "$50", "$48", "$40", "$72", "A", 0.7, 1.60,
         {"B": "M-PCT-OFF-NEW", "C": "M-PCT-ADD-FIXED", "D": "M-PCT-OFF-NEW"},
         "120% of the original is $60, so original = 60 ÷ 1.20 = $50."),
        ("Q030", "Ratios & Percentages", "C-PCT-REV", "Reverse Percentages",
         "After a 25% discount, a jacket costs $75. What was the original price?", "$93.75", "$100", "$56.25", "$90", "B", 1.0, 1.55,
         {"A": "M-PCT-OFF-NEW", "C": "M-PCT-OFF-NEW", "D": "M-PCT-ADD-FIXED"},
         "75% of the original is $75, so original = 75 ÷ 0.75 = $100."),
        ("Q031", "Ratios & Percentages", "C-PCT-REV", "Reverse Percentages",
         "15% of a number is 30. What is the number?", "4.5", "45", "200", "450", "C", 0.3, 1.40,
         {"A": "M-PCT-OFF-NEW", "B": "M-PCT-ADD-FIXED", "D": "M-PCT-BASE-SWAP"},
         "Divide 30 by 0.15 (or find 1% = 2, then multiply by 100) to get 200."),
        ("Q032", "Ratios & Percentages", "C-PCT-REV", "Reverse Percentages",
         "A town's population grew by 10% to 5,500. What was it before?", "4,950", "5,490", "6,050", "5,000", "D", 1.1, 1.50,
         {"A": "M-PCT-OFF-NEW", "B": "M-PCT-ADD-FIXED", "C": "M-PCT-OFF-NEW"},
         "110% of the previous population is 5,500 → 5,500 ÷ 1.10 = 5,000."),

        # --- Ratios & Percentages: Ratios & Proportional Scaling ---
        ("Q033", "Ratios & Percentages", "C-RAT-PROP", "Ratios & Proportional Scaling",
         "Split $60 in the ratio 1 : 2. What is the larger share?", "$40", "$30", "$20", "$45", "A", -0.7, 1.30,
         {"B": "M-RAT-PART-WHOLE", "C": "M-RAT-PART-WHOLE", "D": "M-RAT-ADDITIVE"},
         "Total parts = 1 + 2 = 3. One part = $20, so the larger share (2 parts) = $40."),
        ("Q034", "Ratios & Percentages", "C-RAT-PROP", "Ratios & Proportional Scaling",
         "A recipe uses 2 cups of flour for 3 eggs. How many cups for 9 eggs?", "8", "6", "5", "4.5", "B", -0.5, 1.35,
         {"A": "M-RAT-ADDITIVE", "C": "M-RAT-ADDITIVE", "D": "M-RAT-PART-WHOLE"},
         "Eggs tripled (3 × 3 = 9), so triple flour: 2 × 3 = 6 cups."),
        ("Q035", "Ratios & Percentages", "C-RAT-PROP", "Ratios & Proportional Scaling",
         "In a ratio of red to blue marbles of 3 : 5, what fraction are red?", "3/5", "2/5", "3/8", "5/8", "C", 0.2, 1.50,
         {"A": "M-RAT-PART-WHOLE", "B": "M-RAT-ADDITIVE", "D": "M-RAT-PART-WHOLE"},
         "Total parts = 3 + 5 = 8, so red marbles represent 3/8 of the whole."),
        ("Q036", "Ratios & Percentages", "C-RAT-PROP", "Ratios & Proportional Scaling",
         "If 4 workers paint a wall in 6 hours, how long for 8 workers at the same rate?", "12 hours", "10 hours", "4 hours", "3 hours", "D", 1.2, 1.45,
         {"A": "M-RAT-ADDITIVE", "B": "M-RAT-ADDITIVE", "C": "M-RAT-ADDITIVE"},
         "Doubling the workers halves the time (inverse proportion): 6 ÷ 2 = 3 hours."),

        # --- Number & Geometry: Negative Numbers ---
        ("Q037", "Number & Geometry", "C-NUM-NEG", "Negative Number Operations",
         "What is -5 + 8?", "3", "-3", "-13", "13", "A", -1.0, 1.35,
         {"B": "M-NUM-NEG-MAG", "C": "M-NUM-NEG-SIGN", "D": "M-NUM-NEG-SIGN"},
         "Start at -5 and move 8 units right on the number line to land at 3."),
        ("Q038", "Number & Geometry", "C-NUM-NEG", "Negative Number Operations",
         "Calculate 4 - (-6).", "-2", "10", "-10", "2", "B", -0.1, 1.50,
         {"A": "M-NUM-NEG-SIGN", "C": "M-NUM-NEG-MAG", "D": "M-NUM-NEG-SIGN"},
         "Subtracting a negative is the same as adding a positive: 4 + 6 = 10."),
        ("Q039", "Number & Geometry", "C-NUM-NEG", "Negative Number Operations",
         "What is (-3) × (-7)?", "-21", "-10", "21", "10", "C", 0.0, 1.30,
         {"A": "M-NUM-NEG-SIGN", "B": "M-NUM-NEG-MAG", "D": "M-NUM-NEG-MAG"},
         "Multiplying two negative numbers gives a positive result: 21."),
        ("Q040", "Number & Geometry", "C-NUM-NEG", "Negative Number Operations",
         "Evaluate -8 - (-3) + (-2).", "-13", "-3", "1", "-7", "D", 0.9, 1.45,
         {"A": "M-NUM-NEG-SIGN", "B": "M-NUM-NEG-MAG", "C": "M-NUM-NEG-SIGN"},
         "-8 + 3 - 2 = -5 - 2 = -7."),

        # --- Number & Geometry: Order of Operations ---
        ("Q041", "Number & Geometry", "C-NUM-ORD", "Order of Operations (BIDMAS)",
         "Evaluate 3 + 4 × 2.", "11", "14", "10", "24", "A", -0.9, 1.45,
         {"B": "M-NUM-LEFT-RIGHT", "C": "M-NUM-ADD-BEFORE-MUL", "D": "M-NUM-LEFT-RIGHT"},
         "Multiply before adding: 4 × 2 = 8, then 3 + 8 = 11."),
        ("Q042", "Number & Geometry", "C-NUM-ORD", "Order of Operations (BIDMAS)",
         "Evaluate 20 - 6 ÷ 2 + 1.", "8", "18", "16", "14", "B", 0.3, 1.50,
         {"A": "M-NUM-LEFT-RIGHT", "C": "M-NUM-ADD-BEFORE-MUL", "D": "M-NUM-LEFT-RIGHT"},
         "Divide first (6 ÷ 2 = 3), then work left-to-right: 20 - 3 + 1 = 18."),
        ("Q043", "Number & Geometry", "C-NUM-ORD", "Order of Operations (BIDMAS)",
         "Evaluate 2 × 3².", "36", "12", "18", "24", "C", 0.5, 1.55,
         {"A": "M-NUM-LEFT-RIGHT", "B": "M-NUM-ADD-BEFORE-MUL", "D": "M-NUM-LEFT-RIGHT"},
         "Exponents come before multiplication: 3² = 9, then 2 × 9 = 18."),
        ("Q044", "Number & Geometry", "C-NUM-ORD", "Order of Operations (BIDMAS)",
         "Evaluate (5 + 3)² - 4 × 3.", "180", "22", "52", "52", "C", 0.9, 1.45,
         {"A": "M-NUM-LEFT-RIGHT", "B": "M-NUM-ADD-BEFORE-MUL", "D": "M-NUM-ADD-BEFORE-MUL"},
         "Brackets (8), exponent (64), multiply (12), subtract: 64 - 12 = 52."),

        # --- Number & Geometry: Area vs Perimeter ---
        ("Q045", "Number & Geometry", "C-GEO-AREA", "Area vs. Perimeter",
         "What is the area of a rectangle with length 7 cm and width 4 cm?", "28 cm²", "22 cm", "11 cm²", "14 cm²", "A", -1.1, 1.30,
         {"B": "M-GEO-AREA-PERIM", "C": "M-GEO-AREA-PERIM", "D": "M-GEO-HALF-FORGOT"},
         "Area of a rectangle is length × width = 7 × 4 = 28 cm²."),
        ("Q046", "Number & Geometry", "C-GEO-AREA", "Area vs. Perimeter",
         "What is the perimeter of a rectangle with length 8 cm and width 3 cm?", "24 cm", "22 cm", "11 cm", "12 cm", "B", -0.8, 1.35,
         {"A": "M-GEO-AREA-PERIM", "C": "M-GEO-AREA-PERIM", "D": "M-GEO-HALF-FORGOT"},
         "Perimeter adds all four sides: 8 + 3 + 8 + 3 = 22 cm."),
        ("Q047", "Number & Geometry", "C-GEO-AREA", "Area vs. Perimeter",
         "A triangle has base 10 cm and height 6 cm. What is its area?", "60 cm²", "32 cm", "30 cm²", "16 cm²", "C", -0.1, 1.50,
         {"A": "M-GEO-HALF-FORGOT", "B": "M-GEO-AREA-PERIM", "D": "M-GEO-AREA-PERIM"},
         "Area of a triangle = ½ × base × height = ½ × 10 × 6 = 30 cm²."),
        ("Q048", "Number & Geometry", "C-GEO-AREA", "Area vs. Perimeter",
         "A square has a perimeter of 36 cm. What is its area?", "144 cm²", "18 cm²", "72 cm²", "81 cm²", "D", 0.7, 1.50,
         {"A": "M-GEO-AREA-PERIM", "B": "M-GEO-HALF-FORGOT", "C": "M-GEO-AREA-PERIM"},
         "Each side is 36 ÷ 4 = 9 cm, so area = 9 × 9 = 81 cm²."),
    ]

    # Fix Q044 duplicate option text so all 4 options are distinct
    cleaned: list[dict[str, Any]] = []
    for item in raw:
        (qid, subj, cid, cname, text, oa, ob, oc, od, correct, diff, disc, mmap, expl) = item
        if qid == "Q044":
            od = "34"
        opts = {"A": oa, "B": ob, "C": oc, "D": od}
        assert correct in opts, f"{qid}: invalid correct option"
        assert len(set(opts.values())) == 4, f"{qid}: duplicate option values {opts}"
        assert set(mmap.keys()) == ({"A", "B", "C", "D"} - {correct}), f"{qid}: misconception map keys mismatch"

        cleaned.append(
            {
                "question_id": qid,
                "subject": subj,
                "concept_id": cid,
                "concept_name": cname,
                "question_text": text,
                "option_a": oa,
                "option_b": ob,
                "option_c": oc,
                "option_d": od,
                "correct_option": correct,
                "difficulty_prior": diff,
                "discrimination_prior": disc,
                "misconception_map": {k: _m(v) for k, v in mmap.items()},
                "explanation": expl,
            }
        )
    return cleaned


def sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def simulate_responses(
    questions: list[dict[str, Any]], n_students: int = 80, seed: int = 42
) -> list[dict[str, Any]]:
    """Simulate realistic historical student responses driven by IRT + latent misconceptions."""
    rng = random.Random(seed)
    all_misc_ids = list(MISCONCEPTIONS.keys())
    base_time = datetime(2026, 10, 1, 9, 0, 0, tzinfo=timezone.utc)
    responses: list[dict[str, Any]] = []

    for s_idx in range(1, n_students + 1):
        student_id = f"hist-{s_idx:03d}"
        theta = max(-2.6, min(2.6, rng.gauss(0.0, 1.05)))
        # Assign 1-3 latent misconceptions per student (weighted toward lower ability)
        num_misc = 3 if theta < -0.5 else (2 if theta < 0.7 else 1)
        latent_misc = set(rng.sample(all_misc_ids, k=num_misc))

        # Each student answers 32-40 questions (sparse matrix like Eedi!)
        k_items = rng.randint(30, 40)
        selected_qs = rng.sample(questions, k=k_items)

        for step, q in enumerate(selected_qs):
            p_correct = sigmoid(q["discrimination_prior"] * (theta - q["difficulty_prior"]))
            # Slight penalty if student holds a misconception present on this item
            distractor_misc_ids = [m["misconception_id"] for m in q["misconception_map"].values()]
            matched = [m for m in distractor_misc_ids if m in latent_misc]
            if matched:
                p_correct = max(0.08, p_correct * 0.62)

            is_correct = rng.random() < p_correct
            if is_correct:
                selected_opt = q["correct_option"]
                misc_id = ""
            else:
                wrong_opts = list(q["misconception_map"].keys())
                weights = [
                    3.8 if q["misconception_map"][opt]["misconception_id"] in latent_misc else 1.0
                    for opt in wrong_opts
                ]
                selected_opt = rng.choices(wrong_opts, weights=weights, k=1)[0]
                misc_id = q["misconception_map"][selected_opt]["misconception_id"]

            # Response time: harder items near threshold take slightly longer
            difficulty_gap = abs(theta - q["difficulty_prior"])
            rt_ms = int(max(4500, rng.gauss(22000 - difficulty_gap * 3200 + (3500 if not is_correct else 0), 5500)))
            ts = (base_time + timedelta(days=s_idx % 45, minutes=step * 3)).isoformat()

            responses.append(
                {
                    "student_id": student_id,
                    "question_id": q["question_id"],
                    "selected_option": selected_opt,
                    "is_correct": int(is_correct),
                    "misconception_id": misc_id,
                    "response_time_ms": rt_ms,
                    "timestamp": ts,
                }
            )
    return responses


def attach_summaries(
    questions: list[dict[str, Any]], responses: list[dict[str, Any]]
) -> None:
    by_q: dict[str, list[dict[str, Any]]] = {q["question_id"]: [] for q in questions}
    for r in responses:
        by_q[r["question_id"]].append(r)

    for q in questions:
        rows = by_q[q["question_id"]]
        attempts = len(rows)
        correct_count = sum(r["is_correct"] for r in rows)
        option_counts = {opt: 0 for opt in ("A", "B", "C", "D")}
        misc_counts: dict[str, int] = {}
        for r in rows:
            option_counts[r["selected_option"]] += 1
            if r["misconception_id"]:
                misc_counts[r["misconception_id"]] = misc_counts.get(r["misconception_id"], 0) + 1
        top_misc = max(misc_counts, key=misc_counts.get) if misc_counts else ""
        q["historical_response_summary"] = {
            "attempts": attempts,
            "accuracy": round(correct_count / attempts, 4) if attempts else 0.0,
            "option_counts": option_counts,
            "avg_response_time_ms": round(sum(r["response_time_ms"] for r in rows) / attempts) if attempts else 0,
            "top_misconception_id": top_misc,
            "sample_logs": [
                {
                    "student_id": r["student_id"],
                    "selected_option": r["selected_option"],
                    "is_correct": r["is_correct"],
                }
                for r in rows[:5]
            ],
        }


def write_outputs(questions: list[dict[str, Any]], responses: list[dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    q_fields = [
        "question_id",
        "subject",
        "concept_id",
        "concept_name",
        "question_text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "correct_option",
        "difficulty_prior",
        "discrimination_prior",
        "misconception_map",
        "explanation",
        "historical_response_summary",
    ]
    with QUESTIONS_OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=q_fields)
        writer.writeheader()
        for q in questions:
            row = dict(q)
            row["misconception_map"] = json.dumps(q["misconception_map"], ensure_ascii=False)
            row["historical_response_summary"] = json.dumps(q["historical_response_summary"], ensure_ascii=False)
            writer.writerow(row)

    r_fields = [
        "student_id",
        "question_id",
        "selected_option",
        "is_correct",
        "misconception_id",
        "response_time_ms",
        "timestamp",
    ]
    with RESPONSES_OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=r_fields)
        writer.writeheader()
        writer.writerows(responses)


def main() -> None:
    questions = build_question_bank()
    responses = simulate_responses(questions, n_students=80, seed=42)
    attach_summaries(questions, responses)
    write_outputs(questions, responses)
    print(f"Generated {len(questions)} questions -> {QUESTIONS_OUT}")
    print(f"Generated {len(responses)} historical responses -> {RESPONSES_OUT}")


if __name__ == "__main__":
    main()
