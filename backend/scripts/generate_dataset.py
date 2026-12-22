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
    # --- Intermediate (Inter 11-12) Misconceptions ---
    "M-INT-CHAIN-OMIT": {
        "name": "Omits inner derivative when applying the chain rule",
        "category": "Inter Mathematics",
        "remediation": "For f(g(x)), multiply the outer derivative f'(g(x)) by the inner derivative g'(x).",
    },
    "M-INT-POWER-RULE": {
        "name": "Misapplies power rule or integration constant",
        "category": "Inter Mathematics",
        "remediation": "For d/dx(x^n) = n·x^(n-1) and ∫x^n dx = x^(n+1)/(n+1); check whether differentiating or integrating.",
    },
    "M-INT-DET-ADD": {
        "name": "Adds diagonal products instead of subtracting in 2×2 determinant",
        "category": "Inter Mathematics",
        "remediation": "The determinant of [[a, b], [c, d]] is ad - bc (main diagonal minus anti-diagonal).",
    },
    "M-INT-TRIG-ANGLE": {
        "name": "Drops double-angle or quadrant sign in trigonometry",
        "category": "Inter Mathematics",
        "remediation": "Check the unit-circle quadrant (ASTC) and recall sin(2x) = 2·sin(x)·cos(x).",
    },
    "M-INT-KIN-SIGN": {
        "name": "Ignores deceleration sign or initial velocity in kinematics",
        "category": "Inter Physics",
        "remediation": "Assign a consistent positive direction first; opposing acceleration (like gravity upward) takes a negative sign.",
    },
    "M-INT-SERIES-PAR": {
        "name": "Swaps series and parallel resistor/capacitor formulas",
        "category": "Inter Physics",
        "remediation": "Resistors add directly in series (R_s = R1 + R2) and reciprocally in parallel (1/R_p = 1/R1 + 1/R2); capacitors are the opposite.",
    },
    "M-INT-EQ-KP": {
        "name": "Includes solids/liquids or omits exponents in K_eq expression",
        "category": "Inter Chemistry",
        "remediation": "Write K_eq = [products]^coeff / [reactants]^coeff using only gaseous and aqueous species, raised to stoichiometric powers.",
    },
    "M-INT-HYB-COUNT": {
        "name": "Ignores lone pairs when determining hybridization or geometry",
        "category": "Inter Chemistry",
        "remediation": "Count both sigma bonds AND lone pairs (steric number) around the central atom to determine sp/sp²/sp³ hybridization.",
    },
    "M-INT-BIO-GEN": {
        "name": "Confuses dominant/recessive phenotype ratios or DNA base pairing",
        "category": "Inter Biology",
        "remediation": "In DNA, A pairs with T and G pairs with C (U replaces T in RNA); monohybrid F2 phenotype ratio is 3:1 while genotype ratio is 1:2:1.",
    },
    # --- B.Tech (Engineering) Misconceptions ---
    "M-BT-BIGO-LOG": {
        "name": "Confuses O(log n), O(n), and O(n log n) recurrence bounds",
        "category": "Data Structures & Algorithms",
        "remediation": "Halving search space each step is O(log n); Master Theorem for T(n)=2T(n/2)+O(n) gives O(n log n).",
    },
    "M-BT-DS-ORDER": {
        "name": "Confuses Stack (LIFO), Queue (FIFO), or BST traversal orders",
        "category": "Data Structures & Algorithms",
        "remediation": "Inorder (Left-Root-Right) yields sorted keys on a BST; stacks pop last-in (LIFO) while queues dequeue first-in (FIFO).",
    },
    "M-BT-DP-GREEDY": {
        "name": "Applies greedy choice to 0/1 knapsack or overlapping subproblems",
        "category": "Data Structures & Algorithms",
        "remediation": "0/1 Knapsack lacks the greedy-choice property (unlike Fractional Knapsack) and requires Dynamic Programming.",
    },
    "M-BT-OS-DEADLOCK": {
        "name": "Confuses deadlock conditions, thrashing, or scheduling turnaround time",
        "category": "Operating Systems & DBMS",
        "remediation": "Deadlock requires all 4 Coffman conditions; Turnaround Time = Completion Time - Arrival Time (not Burst Time).",
    },
    "M-BT-DBMS-NF": {
        "name": "Confuses 2NF (partial dependency) with 3NF (transitive dependency)",
        "category": "Operating Systems & DBMS",
        "remediation": "2NF removes partial dependencies on a composite key; 3NF removes transitive dependencies between non-prime attributes.",
    },
    "M-BT-CN-LAYER": {
        "name": "Confuses OSI/TCP-IP layer protocols or CIDR host-bit count",
        "category": "Computer Networks",
        "remediation": "Usable IPv4 hosts in /n subnet = 2^(32 - n) - 2; TCP/UDP operate at Transport (L4), IP/ICMP at Network (L3).",
    },
    "M-BT-EM-EIGEN": {
        "name": "Confuses trace/determinant properties of eigenvalues or Bayes denominator",
        "category": "Engineering Math & Digital Logic",
        "remediation": "Sum of eigenvalues equals the matrix trace and product equals the determinant; digital NAND/NOR are universal gates.",
    },
    # --- GATE CS (2024 & 2025) Misconceptions ---
    "M-GATE-GA-COMB": {
        "name": "Miscounts permutations/sets or confuses arithmetic vs. geometric mean",
        "category": "GATE General Aptitude",
        "remediation": "Check independence vs. double counting (n! per wizard) and use Inclusion-Exclusion |A∪B| = |A| + |B| - |A∩B|.",
    },
    "M-GATE-GA-VERB": {
        "name": "Confuses homophones or misreads sequence difference pattern",
        "category": "GATE General Aptitude",
        "remediation": "Verify word meaning in context ('fazed' = disturbed, 'phased' = staged) and compute second-order differences.",
    },
    "M-GATE-C-EVAL": {
        "name": "Assumes left-to-right argument evaluation or byte-offset pointer math",
        "category": "GATE C & Data Structures",
        "remediation": "In C, pointer difference (q - p) counts elements, not bytes; trace recursion stack frames carefully.",
    },
    "M-GATE-DS-BOUND": {
        "name": "Miscounts internal/leaf nodes or worst-case meld complexity",
        "category": "GATE C & Data Structures",
        "remediation": "In a full binary tree L = I + 1 so I = (n - 1)/2; array heapify/meld takes Θ(n), not Θ(n log n).",
    },
    "M-GATE-OS-SCHED": {
        "name": "Confuses Waiting Time vs. Turnaround Time or DMA unit conversions",
        "category": "GATE OS, DBMS & Architecture",
        "remediation": "Wait = Completion - Arrival - Burst; Turnaround = Completion - Arrival. Convert bytes/s to bits/s (×8).",
    },
    "M-GATE-ARCH-CACHE": {
        "name": "Miscomputes cache index/tag bits or confuses ACID properties",
        "category": "GATE OS, DBMS & Architecture",
        "remediation": "Tag bits = Address bits - Index bits - Block offset bits; Durability guarantees committed writes survive crashes.",
    },
    "M-GATE-CN-FRAG": {
        "name": "Forgets IPv4 8-byte alignment, header overhead, or 2·Tp in Stop-and-Wait",
        "category": "GATE Networks & TOC",
        "remediation": "IPv4 fragment payload must be a multiple of 8 bytes; Stop-and-Wait efficiency is Tt / (Tt + 2·Tp).",
    },
    "M-GATE-TOC-LOGIC": {
        "name": "Reverses implication direction (p → q vs. q → ¬p) or CFG union",
        "category": "GATE Networks & TOC",
        "remediation": "Translate 'A cannot happen when B happens' as B → ¬A; trace each CFG alternative independently.",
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

        # ===================================================================
        # INTERMEDIATE (INTER 11-12): MPC / BiPC (Q049 - Q072)
        # ===================================================================
        # --- Inter Mathematics: Calculus & Derivatives ---
        ("Q049", "Inter Mathematics", "C-INT-CALC", "Calculus & Derivatives",
         "Find d/dx of sin(3x).", "3cos(3x)", "cos(3x)", "-3cos(3x)", "3sin(3x)", "A", -0.6, 1.45,
         {"B": "M-INT-CHAIN-OMIT", "C": "M-INT-TRIG-ANGLE", "D": "M-INT-POWER-RULE"},
         "By the chain rule: d/dx[sin(3x)] = cos(3x) · d/dx(3x) = 3cos(3x)."),
        ("Q050", "Inter Mathematics", "C-INT-CALC", "Calculus & Derivatives",
         "Evaluate ∫ (3x² + 2) dx.", "6x + C", "x³ + 2x + C", "3x³ + 2x + C", "x³ + C", "B", -0.4, 1.40,
         {"A": "M-INT-POWER-RULE", "C": "M-INT-POWER-RULE", "D": "M-INT-CHAIN-OMIT"},
         "Integrate term by term: ∫3x² dx = x³ and ∫2 dx = 2x, plus constant C."),
        ("Q051", "Inter Mathematics", "C-INT-CALC", "Calculus & Derivatives",
         "Find d/dx of (2x + 1)⁴.", "4(2x + 1)³", "(2x + 1)⁵ / 5", "8(2x + 1)³", "2(2x + 1)³", "C", 0.4, 1.55,
         {"A": "M-INT-CHAIN-OMIT", "B": "M-INT-POWER-RULE", "D": "M-INT-POWER-RULE"},
         "Chain rule: 4(2x + 1)³ · d/dx(2x + 1) = 4(2x + 1)³ · 2 = 8(2x + 1)³."),
        ("Q052", "Inter Mathematics", "C-INT-CALC", "Calculus & Derivatives",
         "Evaluate lim(x→0) (sin 5x) / x.", "1", "0", "1/5", "5", "D", 0.7, 1.50,
         {"A": "M-INT-CHAIN-OMIT", "B": "M-INT-TRIG-ANGLE", "C": "M-INT-POWER-RULE"},
         "Rewrite as 5 · (sin 5x)/(5x); as x→0, (sin u)/u → 1, so limit = 5."),

        # --- Inter Mathematics: Matrices & Trigonometry ---
        ("Q053", "Inter Mathematics", "C-INT-MAT", "Matrices & Trigonometry",
         "Find the determinant of [[4, 3], [2, 5]].", "14", "26", "-14", "20", "A", -0.8, 1.35,
         {"B": "M-INT-DET-ADD", "C": "M-INT-DET-ADD", "D": "M-INT-POWER-RULE"},
         "det = (4×5) - (3×2) = 20 - 6 = 14."),
        ("Q054", "Inter Mathematics", "C-INT-MAT", "Matrices & Trigonometry",
         "What is the value of cos(120°)?", "1/2", "-1/2", "√3/2", "-√3/2", "B", 0.1, 1.45,
         {"A": "M-INT-TRIG-ANGLE", "C": "M-INT-TRIG-ANGLE", "D": "M-INT-TRIG-ANGLE"},
         "120° lies in Quadrant II where cosine is negative: cos(180° - 60°) = -cos(60°) = -1/2."),
        ("Q055", "Inter Mathematics", "C-INT-MAT", "Matrices & Trigonometry",
         "If sin(θ) = 3/5 and θ is acute, what is sin(2θ)?", "6/5", "7/25", "24/25", "12/25", "C", 0.6, 1.55,
         {"A": "M-INT-TRIG-ANGLE", "B": "M-INT-POWER-RULE", "D": "M-INT-CHAIN-OMIT"},
         "cos(θ) = 4/5, so sin(2θ) = 2·sin(θ)·cos(θ) = 2·(3/5)·(4/5) = 24/25."),
        ("Q056", "Inter Mathematics", "C-INT-MAT", "Matrices & Trigonometry",
         "If A is a 2×3 matrix and B is a 3×4 matrix, what is the order of AB?", "3×3", "3×2", "4×2", "2×4", "D", -0.5, 1.30,
         {"A": "M-INT-DET-ADD", "B": "M-INT-DET-ADD", "C": "M-INT-TRIG-ANGLE"},
         "(m×n) · (n×p) produces an m×p matrix, so (2×3) · (3×4) gives 2×4."),

        # --- Inter Physics: Kinematics & Motion ---
        ("Q057", "Inter Physics", "C-INT-KIN", "Kinematics & Laws of Motion",
         "A ball is thrown straight up at 20 m/s (g = 10 m/s²). How long to reach maximum height?", "2 s", "4 s", "1 s", "200 s", "A", -0.7, 1.35,
         {"B": "M-INT-KIN-SIGN", "C": "M-INT-KIN-SIGN", "D": "M-INT-POWER-RULE"},
         "At max height v = 0. Using v = u - gt: 0 = 20 - 10t → t = 2 s."),
        ("Q058", "Inter Physics", "C-INT-KIN", "Kinematics & Laws of Motion",
         "A car accelerates uniformly from 10 m/s to 30 m/s in 4 s. Distance covered is:", "120 m", "80 m", "40 m", "160 m", "B", 0.0, 1.45,
         {"A": "M-INT-KIN-SIGN", "C": "M-INT-KIN-SIGN", "D": "M-INT-POWER-RULE"},
         "Average velocity = (10 + 30)/2 = 20 m/s, so s = 20 × 4 = 80 m."),
        ("Q059", "Inter Physics", "C-INT-KIN", "Kinematics & Laws of Motion",
         "A 4 kg block is pushed by 20 N on a surface with 8 N friction. Acceleration is:", "5 m/s²", "7 m/s²", "3 m/s²", "48 m/s²", "C", -0.2, 1.40,
         {"A": "M-INT-KIN-SIGN", "B": "M-INT-KIN-SIGN", "D": "M-INT-POWER-RULE"},
         "Net force F_net = 20 - 8 = 12 N, so a = F_net / m = 12 / 4 = 3 m/s²."),
        ("Q060", "Inter Physics", "C-INT-KIN", "Kinematics & Laws of Motion",
         "Kinetic energy of a 2 kg mass moving at 6 m/s is:", "12 J", "6 J", "72 J", "36 J", "D", -0.5, 1.35,
         {"A": "M-INT-POWER-RULE", "B": "M-INT-KIN-SIGN", "C": "M-INT-POWER-RULE"},
         "KE = ½mv² = ½ × 2 × 6² = 36 J."),

        # --- Inter Physics: Electrostatics & Circuits ---
        ("Q061", "Inter Physics", "C-INT-ELEC", "Electrostatics & Circuits",
         "Two 6 Ω resistors are connected in parallel. Their equivalent resistance is:", "3 Ω", "12 Ω", "6 Ω", "1/3 Ω", "A", -0.6, 1.45,
         {"B": "M-INT-SERIES-PAR", "C": "M-INT-SERIES-PAR", "D": "M-INT-SERIES-PAR"},
         "1/R_eq = 1/6 + 1/6 = 2/6 = 1/3, so R_eq = 3 Ω."),
        ("Q062", "Inter Physics", "C-INT-ELEC", "Electrostatics & Circuits",
         "Two 4 μF capacitors are connected in series. Equivalent capacitance is:", "8 μF", "2 μF", "4 μF", "16 μF", "B", 0.3, 1.55,
         {"A": "M-INT-SERIES-PAR", "C": "M-INT-SERIES-PAR", "D": "M-INT-POWER-RULE"},
         "Capacitors in series combine reciprocally: 1/C_eq = 1/4 + 1/4 → C_eq = 2 μF."),
        ("Q063", "Inter Physics", "C-INT-ELEC", "Electrostatics & Circuits",
         "If the distance between two point charges is doubled, the Coulomb force becomes:", "2 times", "1/2 times", "1/4 times", "4 times", "C", 0.1, 1.45,
         {"A": "M-INT-POWER-RULE", "B": "M-INT-POWER-RULE", "D": "M-INT-KIN-SIGN"},
         "Coulomb's law follows inverse-square (1/r²): doubling r scales force by 1/2² = 1/4."),
        ("Q064", "Inter Physics", "C-INT-ELEC", "Electrostatics & Circuits",
         "Power dissipated by a 5 Ω resistor carrying a 2 A current is:", "10 W", "2.5 W", "50 W", "20 W", "D", 0.2, 1.40,
         {"A": "M-INT-POWER-RULE", "B": "M-INT-SERIES-PAR", "C": "M-INT-POWER-RULE"},
         "P = I²R = 2² × 5 = 4 × 5 = 20 W."),

        # --- Inter Chemistry: Chemical Equilibrium & Bonding ---
        ("Q065", "Inter Chemistry", "C-INT-CHEM", "Chemical Equilibrium & Bonding",
         "For N₂(g) + 3H₂(g) ⇌ 2NH₃(g), what is Kc?", "[NH₃]² / ([N₂][H₂]³)", "[NH₃] / ([N₂][H₂])", "2[NH₃] / ([N₂] + 3[H₂])", "([N₂][H₂]³) / [NH₃]²", "A", -0.3, 1.50,
         {"B": "M-INT-EQ-KP", "C": "M-INT-EQ-KP", "D": "M-INT-EQ-KP"},
         "Kc = [products]^coeff / [reactants]^coeff = [NH₃]² / ([N₂][H₂]³)."),
        ("Q066", "Inter Chemistry", "C-INT-CHEM", "Chemical Equilibrium & Bonding",
         "What is the hybridization of Nitrogen in NH₃?", "sp", "sp³", "sp²", "sp³d", "B", 0.2, 1.50,
         {"A": "M-INT-HYB-COUNT", "C": "M-INT-HYB-COUNT", "D": "M-INT-HYB-COUNT"},
         "Nitrogen has 3 N-H sigma bonds + 1 lone pair = steric number 4 → sp³ hybridization."),
        ("Q067", "Inter Chemistry", "C-INT-CHEM", "Chemical Equilibrium & Bonding",
         "What is the pH of a 0.001 M HCl (strong acid) aqueous solution at 25°C?", "1", "11", "3", "4", "C", -0.5, 1.40,
         {"A": "M-INT-EQ-KP", "B": "M-INT-KIN-SIGN", "D": "M-INT-EQ-KP"},
         "[H⁺] = 10⁻³ M, so pH = -log₁₀(10⁻³) = 3."),
        ("Q068", "Inter Chemistry", "C-INT-CHEM", "Chemical Equilibrium & Bonding",
         "In CaCO₃(s) ⇌ CaO(s) + CO₂(g), which species appears in Kp?", "P(CaO)·P(CO₂)/P(CaCO₃)", "P(CaO)·P(CO₂)", "1 / P(CO₂)", "P(CO₂)", "D", 0.6, 1.55,
         {"A": "M-INT-EQ-KP", "B": "M-INT-EQ-KP", "C": "M-INT-EQ-KP"},
         "Pure solids have unit activity and are omitted from Kp, leaving Kp = P(CO₂)."),

        # --- Inter Biology: Cell Biology & Genetics ---
        ("Q069", "Inter Biology", "C-INT-BIO", "Cell Biology & Genetics",
         "In a monohybrid cross Tt × Tt, what is the expected phenotypic ratio?", "3 : 1", "1 : 2 : 1", "1 : 1", "9 : 3 : 3 : 1", "A", -0.6, 1.35,
         {"B": "M-INT-BIO-GEN", "C": "M-INT-BIO-GEN", "D": "M-INT-BIO-GEN"},
         "TT, Tt, and Tt show the dominant trait (3) while tt shows recessive (1) → 3 : 1."),
        ("Q070", "Inter Biology", "C-INT-BIO", "Cell Biology & Genetics",
         "Which mRNA codon sequence is transcribed from the DNA template 3'-TAC-5'?", "5'-TAC-3'", "5'-AUG-3'", "5'-ATG-3'", "5'-UAC-3'", "B", 0.3, 1.50,
         {"A": "M-INT-BIO-GEN", "C": "M-INT-BIO-GEN", "D": "M-INT-BIO-GEN"},
         "RNA pairs A→U, T→A, C→G, so 3'-TAC-5' transcribes to 5'-AUG-3'."),
        ("Q071", "Inter Biology", "C-INT-BIO", "Cell Biology & Genetics",
         "How many daughter cells are produced at the end of meiosis II from one diploid cell?", "2 diploid", "2 haploid", "4 haploid", "4 diploid", "C", -0.3, 1.40,
         {"A": "M-INT-BIO-GEN", "B": "M-INT-BIO-GEN", "D": "M-INT-BIO-GEN"},
         "Meiosis halves chromosome number and divides twice, yielding 4 haploid gametes."),
        ("Q072", "Inter Biology", "C-INT-BIO", "Cell Biology & Genetics",
         "Which organelle synthesizes ATP via oxidative phosphorylation in eukaryotes?", "Ribosome", "Golgi apparatus", "Lysosome", "Mitochondrion", "D", -1.0, 1.25,
         {"A": "M-INT-BIO-GEN", "B": "M-INT-BIO-GEN", "C": "M-INT-BIO-GEN"},
         "The inner mitochondrial membrane houses the electron transport chain and ATP synthase."),

        # ===================================================================
        # B.TECH (ENGINEERING): CSE / IT / ECE (Q073 - Q096)
        # ===================================================================
        # --- Data Structures & Algorithms: Trees, Graphs & Complexity ---
        ("Q073", "Data Structures & Algorithms", "C-BT-DSA", "Trees, Graphs & Complexity",
         "What is the tight worst-case time complexity of Binary Search on a sorted array of n items?", "O(log n)", "O(n)", "O(n log n)", "O(1)", "A", -0.9, 1.40,
         {"B": "M-BT-BIGO-LOG", "C": "M-BT-BIGO-LOG", "D": "M-BT-BIGO-LOG"},
         "Each comparison halves the search interval, requiring at most ⌊log₂ n⌋ + 1 steps: O(log n)."),
        ("Q074", "Data Structures & Algorithms", "C-BT-DSA", "Trees, Graphs & Complexity",
         "Which traversal of a Binary Search Tree (BST) visits keys in non-decreasing sorted order?", "Preorder", "Inorder", "Postorder", "Level-order", "B", -0.5, 1.45,
         {"A": "M-BT-DS-ORDER", "C": "M-BT-DS-ORDER", "D": "M-BT-DS-ORDER"},
         "Inorder (Left → Root → Right) visits smaller left-subtree keys before Root, then larger right-subtree keys."),
        ("Q075", "Data Structures & Algorithms", "C-BT-DSA", "Trees, Graphs & Complexity",
         "Solve the Merge Sort recurrence T(n) = 2T(n/2) + Θ(n).", "Θ(n)", "Θ(log n)", "Θ(n log n)", "Θ(n²)", "C", 0.1, 1.50,
         {"A": "M-BT-BIGO-LOG", "B": "M-BT-BIGO-LOG", "D": "M-BT-BIGO-LOG"},
         "By Master Theorem Case 2 (a=2, b=2, f(n)=Θ(n^log_b a)), T(n) = Θ(n log n)."),
        ("Q076", "Data Structures & Algorithms", "C-BT-DSA", "Trees, Graphs & Complexity",
         "Which data structure is used by Breadth-First Search (BFS) on a graph?", "Stack", "Priority Queue only", "Disjoint Set", "Queue", "D", -0.7, 1.35,
         {"A": "M-BT-DS-ORDER", "B": "M-BT-DS-ORDER", "C": "M-BT-DS-ORDER"},
         "BFS explores vertices level-by-level in FIFO order using a Queue."),

        # --- Data Structures & Algorithms: Dynamic Programming & Hashing ---
        ("Q077", "Data Structures & Algorithms", "C-BT-DP", "Dynamic Programming & Hashing",
         "Which algorithm design paradigm guarantees optimality for the 0/1 Knapsack problem?", "Dynamic Programming", "Greedy by value/weight", "Binary Search", "BFS", "A", 0.2, 1.55,
         {"B": "M-BT-DP-GREEDY", "C": "M-BT-BIGO-LOG", "D": "M-BT-DS-ORDER"},
         "0/1 Knapsack has overlapping subproblems where greedy by value/weight can fail; DP guarantees optimality."),
        ("Q078", "Data Structures & Algorithms", "C-BT-DP", "Dynamic Programming & Hashing",
         "What is the expected O(1) lookup assumption in a hash table with chaining?", "Sorted buckets", "Simple uniform hashing & bounded load factor", "Zero collisions", "Tree rotation", "B", 0.4, 1.45,
         {"A": "M-BT-DS-ORDER", "C": "M-BT-BIGO-LOG", "D": "M-BT-DS-ORDER"},
         "With uniform hashing and load factor α = O(1), expected chain length is O(1)."),
        ("Q079", "Data Structures & Algorithms", "C-BT-DP", "Dynamic Programming & Hashing",
         "In Dijkstra's algorithm, what edge property can cause incorrect shortest paths?", "Zero-weight edges", "Disconnected components", "Negative-weight edges", "Self-loops", "C", 0.3, 1.55,
         {"A": "M-BT-DP-GREEDY", "B": "M-BT-DS-ORDER", "D": "M-BT-DS-ORDER"},
         "Dijkstra greedily finalizes minimum-distance vertices assuming path weights never decrease later."),
        ("Q080", "Data Structures & Algorithms", "C-BT-DP", "Dynamic Programming & Hashing",
         "Time complexity of Longest Common Subsequence (LCS) for strings of length m and n is:", "O(m + n)", "O(2^(m+n))", "O(m log n)", "O(m · n)", "D", 0.0, 1.40,
         {"A": "M-BT-BIGO-LOG", "B": "M-BT-DP-GREEDY", "C": "M-BT-BIGO-LOG"},
         "The 2D DP table has (m + 1) × (n + 1) states, each computed in O(1) time → O(m·n)."),

        # --- Operating Systems & DBMS: OS Scheduling & Memory ---
        ("Q081", "Operating Systems & DBMS", "C-BT-OS", "OS Scheduling, Deadlocks & Memory",
         "Which of the following is NOT one of the 4 Coffman conditions for deadlock?", "Preemption allowed", "Mutual Exclusion", "Hold and Wait", "Circular Wait", "A", -0.3, 1.45,
         {"B": "M-BT-OS-DEADLOCK", "C": "M-BT-OS-DEADLOCK", "D": "M-BT-OS-DEADLOCK"},
         "Deadlock requires NO preemption (alongside Mutual Exclusion, Hold and Wait, and Circular Wait)."),
        ("Q082", "Operating Systems & DBMS", "C-BT-OS", "OS Scheduling, Deadlocks & Memory",
         "For a process arriving at t=2 and completing at t=11 (burst=6), Turnaround Time is:", "6", "9", "11", "3", "B", 0.2, 1.50,
         {"A": "M-BT-OS-DEADLOCK", "C": "M-BT-OS-DEADLOCK", "D": "M-BT-OS-DEADLOCK"},
         "Turnaround Time = Completion Time - Arrival Time = 11 - 2 = 9 (Waiting Time = 9 - 6 = 3)."),
        ("Q083", "Operating Systems & DBMS", "C-BT-OS", "OS Scheduling, Deadlocks & Memory",
         "Which page replacement anomaly causes MORE page faults when allocating more frames?", "Thrashing", "Starvation", "Belady's Anomaly", "Internal Fragmentation", "C", 0.5, 1.50,
         {"A": "M-BT-OS-DEADLOCK", "B": "M-BT-OS-DEADLOCK", "D": "M-BT-OS-DEADLOCK"},
         "FIFO can suffer from Belady's anomaly; stack algorithms like LRU never do."),
        ("Q084", "Operating Systems & DBMS", "C-BT-OS", "OS Scheduling, Deadlocks & Memory",
         "A Translation Lookaside Buffer (TLB) is used primarily to speed up:", "Disk seek time", "Context switching of registers", "TCP packet buffering", "Virtual-to-physical address translation", "D", -0.4, 1.40,
         {"A": "M-BT-OS-DEADLOCK", "B": "M-BT-OS-DEADLOCK", "C": "M-BT-CN-LAYER"},
         "The TLB is a fast hardware cache storing recent page-table translations."),

        # --- Operating Systems & DBMS: Normalization & Transactions ---
        ("Q085", "Operating Systems & DBMS", "C-BT-DBMS", "DBMS Normalization & ACID",
         "Removing transitive dependencies between non-prime attributes brings a 2NF table to:", "3NF", "1NF", "2NF", "4NF", "A", -0.2, 1.50,
         {"B": "M-BT-DBMS-NF", "C": "M-BT-DBMS-NF", "D": "M-BT-DBMS-NF"},
         "2NF removes partial dependencies; 3NF removes transitive dependencies (A → B → C)."),
        ("Q086", "Operating Systems & DBMS", "C-BT-DBMS", "DBMS Normalization & ACID",
         "In ACID transactions, which property ensures committed changes survive a power crash?", "Isolation", "Durability", "Atomicity", "Consistency", "B", -0.6, 1.35,
         {"A": "M-BT-DBMS-NF", "C": "M-BT-DBMS-NF", "D": "M-BT-DBMS-NF"},
         "Durability guarantees that once a transaction commits, its effects persist in non-volatile storage."),
        ("Q087", "Operating Systems & DBMS", "C-BT-DBMS", "DBMS Normalization & ACID",
         "Which SQL clause filters groups AFTER aggregation (GROUP BY)?", "WHERE", "ORDER BY", "HAVING", "DISTINCT", "C", -0.3, 1.45,
         {"A": "M-BT-DBMS-NF", "B": "M-BT-DBMS-NF", "D": "M-BT-DBMS-NF"},
         "WHERE filters individual rows before grouping; HAVING filters aggregated groups."),
        ("Q088", "Operating Systems & DBMS", "C-BT-DBMS", "DBMS Normalization & ACID",
         "In a relation R(A, B, C) with candidate key (A, B), the dependency A → C violates:", "1NF", "3NF only", "4NF only", "2NF", "D", 0.7, 1.55,
         {"A": "M-BT-DBMS-NF", "B": "M-BT-DBMS-NF", "C": "M-BT-DBMS-NF"},
         "Since C depends on proper subset A of composite key (A, B), it is a partial dependency violating 2NF."),

        # --- Computer Networks: TCP/IP, Subnetting & Routing ---
        ("Q089", "Computer Networks", "C-BT-CN", "TCP/IP, Subnetting & Routing",
         "How many usable host IPv4 addresses are in a /26 subnet?", "62", "64", "30", "126", "A", 0.4, 1.55,
         {"B": "M-BT-CN-LAYER", "C": "M-BT-CN-LAYER", "D": "M-BT-CN-LAYER"},
         "Host bits = 32 - 26 = 6. Usable hosts = 2⁶ - 2 = 64 - 2 = 62 (excluding network & broadcast)."),
        ("Q090", "Computer Networks", "C-BT-CN", "TCP/IP, Subnetting & Routing",
         "Which TCP handshake sequence establishes a reliable connection?", "ACK → SYN → FIN", "SYN → SYN-ACK → ACK", "SYN → ACK → FIN", "UDP → SYN → ACK", "B", -0.8, 1.35,
         {"A": "M-BT-CN-LAYER", "C": "M-BT-CN-LAYER", "D": "M-BT-CN-LAYER"},
         "TCP uses a 3-way handshake: client sends SYN, server replies SYN-ACK, client sends ACK."),
        ("Q091", "Computer Networks", "C-BT-CN", "TCP/IP, Subnetting & Routing",
         "At which OSI layer does an IP router primarily forward packets?", "Layer 2 (Data Link)", "Layer 4 (Transport)", "Layer 3 (Network)", "Layer 7 (Application)", "C", -0.5, 1.40,
         {"A": "M-BT-CN-LAYER", "B": "M-BT-CN-LAYER", "D": "M-BT-CN-LAYER"},
         "Routers inspect IP addresses at Layer 3 (Network); switches operate at Layer 2."),
        ("Q092", "Computer Networks", "C-BT-CN", "TCP/IP, Subnetting & Routing",
         "Which protocol resolves an IPv4 address to a local MAC address on a LAN?", "DNS", "DHCP", "ICMP", "ARP", "D", -0.2, 1.40,
         {"A": "M-BT-CN-LAYER", "B": "M-BT-CN-LAYER", "C": "M-BT-CN-LAYER"},
         "Address Resolution Protocol (ARP) maps known IPv4 addresses to hardware MAC addresses."),

        # --- Engineering Math & Digital Logic ---
        ("Q093", "Engineering Math & Digital Logic", "C-BT-EMATH", "Linear Algebra, Prob & Digital Logic",
         "For matrix M = [[5, 2], [1, 3]], what is the sum of its eigenvalues?", "8", "13", "15", "2", "A", 0.3, 1.50,
         {"B": "M-BT-EM-EIGEN", "C": "M-BT-EM-EIGEN", "D": "M-BT-EM-EIGEN"},
         "The sum of eigenvalues equals the trace of the matrix: 5 + 3 = 8."),
        ("Q094", "Engineering Math & Digital Logic", "C-BT-EMATH", "Linear Algebra, Prob & Digital Logic",
         "Which pair of single logic gates are BOTH individually universal gates?", "AND and OR", "NAND and NOR", "XOR and XNOR", "AND and NOT", "B", -0.7, 1.35,
         {"A": "M-BT-EM-EIGEN", "C": "M-BT-EM-EIGEN", "D": "M-BT-EM-EIGEN"},
         "Any Boolean function can be built using only NAND gates or only NOR gates."),
        ("Q095", "Engineering Math & Digital Logic", "C-BT-EMATH", "Linear Algebra, Prob & Digital Logic",
         "Boolean simplification of A + A'·B equals:", "A·B", "B", "A + B", "A'", "C", 0.5, 1.55,
         {"A": "M-BT-EM-EIGEN", "B": "M-BT-EM-EIGEN", "D": "M-BT-EM-EIGEN"},
         "By absorption/distribution: A + A'B = (A + A')(A + B) = 1·(A + B) = A + B."),
        ("Q096", "Engineering Math & Digital Logic", "C-BT-EMATH", "Linear Algebra, Prob & Digital Logic",
         "How many flip-flops are required to build a modulo-16 binary ripple counter?", "16", "8", "2", "4", "D", 0.0, 1.45,
         {"A": "M-BT-EM-EIGEN", "B": "M-BT-EM-EIGEN", "C": "M-BT-EM-EIGEN"},
         "n flip-flops yield 2^n states; 2⁴ = 16 states require 4 flip-flops."),

        # ===================================================================
        # GATE CS (2024 & 2025): CS1 & CS2 Official Papers (Q097 - Q120)
        # ===================================================================
        # --- GATE General Aptitude ---
        ("Q097", "GATE General Aptitude", "C-GATE-GA", "Verbal & Quantitative Aptitude",
         "[GATE 2024 CS2] [walk → jog → sprint] is analogous to [bothered → ________ → daunted].", "phased", "phrased", "fazed", "fused", "C", -0.6, 1.35,
         {"A": "M-GATE-GA-VERB", "B": "M-GATE-GA-VERB", "D": "M-GATE-GA-VERB"},
         "Bothered < fazed (disturbed/disconcerted) < daunted; 'phased' and 'phrased' are unrelated homophones."),
        ("Q098", "GATE General Aptitude", "C-GATE-GA", "Verbal & Quantitative Aptitude",
         "[GATE 2024 CS2] Two wizards mix 4 elements (water, air, fire, earth) in all possible orders independently. Attempts made by each wizard?", "24", "48", "16", "12", "A", -0.4, 1.45,
         {"B": "M-GATE-GA-COMB", "C": "M-GATE-GA-COMB", "D": "M-GATE-GA-COMB"},
         "Each wizard independently tests 4! = 24 permutations of the 4 elements."),
        ("Q099", "GATE General Aptitude", "C-GATE-GA", "Verbal & Quantitative Aptitude",
         "[GATE 2024 CS2] Out of 10,000 students, 1,500 like neither core nor other branches. Core is 1/4th of other; 500 like both. How many like core?", "1,800", "3,500", "1,600", "1,500", "A", 0.3, 1.50,
         {"B": "M-GATE-GA-COMB", "C": "M-GATE-GA-COMB", "D": "M-GATE-GA-COMB"},
         "|C ∪ O| = 10000 - 1500 = 8500. With |O| = 4|C| and |C ∩ O| = 500: |C| + 4|C| - 500 = 8500 → |C| = 1,800."),
        ("Q100", "GATE General Aptitude", "C-GATE-GA", "Verbal & Quantitative Aptitude",
         "[GATE 2024 CS2] For positive x, y, if ln((x+y)/2) = 1/2 [ln(x) + ln(y)], then x/y + y/x equals:", "1", "1/2", "2", "4", "C", 0.4, 1.55,
         {"A": "M-GATE-GA-COMB", "B": "M-GATE-GA-COMB", "D": "M-GATE-GA-COMB"},
         "(x+y)/2 = √(xy) implies AM = GM, so x = y, giving x/y + y/x = 1 + 1 = 2."),
        ("Q101", "GATE General Aptitude", "C-GATE-GA", "Verbal & Quantitative Aptitude",
         "[GATE 2024 CS2] In the sequence 6, 9, 14, x, 30, 41, a possible value of x is:", "25", "21", "18", "20", "B", -0.8, 1.35,
         {"A": "M-GATE-GA-VERB", "C": "M-GATE-GA-VERB", "D": "M-GATE-GA-VERB"},
         "Consecutive differences increase by 2 (+3, +5, +7, +9, +11), so x = 14 + 7 = 21."),
        ("Q102", "GATE General Aptitude", "C-GATE-GA", "Verbal & Quantitative Aptitude",
         "[GATE 2025 CS1] Class mean was 30.8; 42 was misread as 24. After fixing, mean becomes 31.4. Number of students?", "25", "28", "30", "32", "C", -0.1, 1.45,
         {"A": "M-GATE-GA-COMB", "B": "M-GATE-GA-COMB", "D": "M-GATE-GA-COMB"},
         "Total marks increase by 42 - 24 = 18; mean increases by 0.6, so N = 18 / 0.6 = 30."),

        # --- GATE C & Data Structures ---
        ("Q103", "GATE C & Data Structures", "C-GATE-CDS", "C Semantics & Data Structures",
         "[GATE 2024 CS2] g(p)/h(q) print p/q and return it. f(x,y) calls g(x); h(y). With right-to-left arg eval, f(g(10), h(20)) prints:", "20101020", "10202010", "20102010", "10201020", "A", 0.5, 1.55,
         {"B": "M-GATE-C-EVAL", "C": "M-GATE-C-EVAL", "D": "M-GATE-C-EVAL"},
         "Args evaluate right-to-left: h(20) prints 20, g(10) prints 10; then f executes g(10)→10, h(20)→20."),
        ("Q104", "GATE C & Data Structures", "C-GATE-CDS", "C Semantics & Data Structures",
         "[GATE 2024 CS2] double a[2]={20.0,25.0}, *p=a, *q=p+1; printf(\"%d,%d\", (int)(q-p), (int)(*q-*p)); prints:", "4,8", "1,5", "8,5", "1,8", "B", 0.1, 1.50,
         {"A": "M-GATE-C-EVAL", "C": "M-GATE-C-EVAL", "D": "M-GATE-C-EVAL"},
         "q - p is pointer difference in elements (1), and *q - *p = 25.0 - 20.0 = 5."),
        ("Q105", "GATE C & Data Structures", "C-GATE-CDS", "C Semantics & Data Structures",
         "[GATE 2024 CS1] int a=6, b=0; while(a<10){ a = a/12 + 1; a += b; } printf(\"%d\", a); — What happens?", "Prints 9", "Prints 10", "Stuck in infinite loop", "Prints 6", "C", -0.3, 1.45,
         {"A": "M-GATE-C-EVAL", "B": "M-GATE-C-EVAL", "D": "M-GATE-C-EVAL"},
         "Integer division 6/12 = 0, so a becomes 1 and 1/12 + 1 = 1 forever (infinite loop)."),
        ("Q106", "GATE C & Data Structures", "C-GATE-CDS", "C Semantics & Data Structures",
         "[GATE 2024 CS1] fX() reads char a; if(a!='\\n'){ fX(); } if(a!='\\n') putchar(a); Input: 1234\\n. Output?", "Will not terminate", "Terminates with no output", "4321", "1234", "C", -0.5, 1.40,
         {"A": "M-GATE-C-EVAL", "B": "M-GATE-C-EVAL", "D": "M-GATE-C-EVAL"},
         "putchar(a) executes while unwinding recursion, printing characters in reverse order: 4321."),
        ("Q107", "GATE C & Data Structures", "C-GATE-CDS", "C Semantics & Data Structures",
         "[GATE 2025 CS2] In a binary tree T with n > 0 nodes where every node has 0 or 2 children, how many nodes have 2 children?", "(n - 2)/2", "(n - 1)/2", "n/2", "(n + 1)/2", "B", -0.2, 1.50,
         {"A": "M-GATE-DS-BOUND", "C": "M-GATE-DS-BOUND", "D": "M-GATE-DS-BOUND"},
         "In a full binary tree, leaves L = I + 1. Since n = L + I = 2I + 1, internal nodes I = (n - 1)/2."),
        ("Q108", "GATE C & Data Structures", "C-GATE-CDS", "C Semantics & Data Structures",
         "[GATE 2025 CS2] Worst-case meld complexity of size-n (P) unsorted DLL w/ head+tail, (Q) array Min-heap, (R) BST:", "P: Θ(1), Q: Θ(n), R: Θ(n)", "P: Θ(1), Q: Θ(n log n), R: Θ(n)", "P: Θ(n), Q: Θ(n log n), R: Θ(n²)", "P: Θ(1), Q: Θ(n), R: Θ(n log n)", "A", 0.7, 1.60,
         {"B": "M-GATE-DS-BOUND", "C": "M-GATE-DS-BOUND", "D": "M-GATE-DS-BOUND"},
         "DLL links tail→head in Θ(1); array heap builds in Θ(n); two BSTs merge sorted arrays & rebuild in Θ(n)."),

        # --- GATE OS, DBMS & Architecture ---
        ("Q109", "GATE OS, DBMS & Architecture", "C-GATE-SYS", "OS, DBMS & Computer Architecture",
         "[GATE 2024 CS2] 4 MHz CPU, DMA transfers 8 bytes/cycle using 1% of CPU cycles. DMA transfer rate (bits/sec)?", "2,56,000", "3,200", "25,60,000", "32,000", "C", 0.2, 1.50,
         {"A": "M-GATE-OS-SCHED", "B": "M-GATE-OS-SCHED", "D": "M-GATE-OS-SCHED"},
         "Cycles/s = 4×10⁶ × 0.01 = 40,000; bytes/s = 40,000 × 8 = 320,000; bits/s = 320,000 × 8 = 25,60,000."),
        ("Q110", "GATE OS, DBMS & Architecture", "C-GATE-SYS", "OS, DBMS & Computer Architecture",
         "[GATE 2024 CS2] After DBMS confirms commit, transaction effects persist even if crash occurs before disk flush. Property:", "durability", "atomicity", "consistency", "isolation", "A", -0.8, 1.35,
         {"B": "M-GATE-ARCH-CACHE", "C": "M-GATE-ARCH-CACHE", "D": "M-GATE-ARCH-CACHE"},
         "Durability ensures committed transactions survive system crashes."),
        ("Q111", "GATE OS, DBMS & Architecture", "C-GATE-SYS", "OS, DBMS & Computer Architecture",
         "[GATE 2024 CS2] Processes A(0,10), B(2,6), C(4,3), D(6,7) [arrival, burst]. Avg waiting time for SRTF and NP-SJF?", "SRTF = 6, NP-SJF = 7", "SRTF = 6, NP-SJF = 7.5", "SRTF = 7, NP-SJF = 7.5", "SRTF = 7, NP-SJF = 8.5", "B", 0.6, 1.55,
         {"A": "M-GATE-OS-SCHED", "C": "M-GATE-OS-SCHED", "D": "M-GATE-OS-SCHED"},
         "SRTF waits: A=16, B=3, C=0, D=5 (avg 6); NP-SJF waits: A=0, C=6, B=11, D=13 (avg 7.5)."),
        ("Q112", "GATE OS, DBMS & Architecture", "C-GATE-SYS", "OS, DBMS & Computer Architecture",
         "[GATE 2025 CS2] P1..P4 arrive at 0, 1, 2, 8 ms with bursts 10, 13, 6, 9 ms. Average turnaround time under SRTF (ms)?", "22", "15", "37", "19", "D", 0.5, 1.55,
         {"A": "M-GATE-OS-SCHED", "B": "M-GATE-OS-SCHED", "C": "M-GATE-OS-SCHED"},
         "Completions: P3=8, P1=16, P4=25, P2=38 → TATs = 6, 16, 17, 37 → avg = 76/4 = 19 ms."),
        ("Q113", "GATE OS, DBMS & Architecture", "C-GATE-SYS", "OS, DBMS & Computer Architecture",
         "[GATE 2025 CS2] Direct-mapped cache: 4-bit tag, 12-bit index, 1-byte block. Main memory & cache sizes?", "64 KB and 4 KB", "128 KB and 16 KB", "64 KB and 8 KB", "128 KB and 6 KB", "A", -0.1, 1.45,
         {"B": "M-GATE-ARCH-CACHE", "C": "M-GATE-ARCH-CACHE", "D": "M-GATE-ARCH-CACHE"},
         "Address = 4 + 12 + 0 = 16 bits → 64 KB main memory; 2¹² × 1 B = 4 KB cache."),
        ("Q114", "GATE OS, DBMS & Architecture", "C-GATE-SYS", "OS, DBMS & Computer Architecture",
         "[GATE 2025 CS1] 1 MB memory (20-bit addr), 16 KB direct-mapped cache, 16 B block. Total bits to store all tags?", "6 × 2¹⁰", "8 × 2¹⁰", "2¹²", "2¹⁴", "A", 0.4, 1.50,
         {"B": "M-GATE-ARCH-CACHE", "C": "M-GATE-ARCH-CACHE", "D": "M-GATE-ARCH-CACHE"},
         "1024 blocks (10 index bits), 4 offset bits → 6 tag bits per block → 6 × 2¹⁰ total tag bits."),

        # --- GATE Networks & TOC ---
        ("Q115", "GATE Networks & TOC", "C-GATE-NET", "Networks, TOC & Logic",
         "[GATE 2024 CS2] p: Fail grade can be given; q: Score > 50%. 'Fail grade cannot be given when score > 50%' is:", "q → ¬p", "q → p", "p → q", "¬p → q", "A", -0.7, 1.40,
         {"B": "M-GATE-TOC-LOGIC", "C": "M-GATE-TOC-LOGIC", "D": "M-GATE-TOC-LOGIC"},
         "'Cannot p when q' means if q holds then ¬p holds: q → ¬p."),
        ("Q116", "GATE Networks & TOC", "C-GATE-NET", "Networks, TOC & Logic",
         "[GATE 2024 CS2] Which CIDR prefix represents 10.12.2.0 to 10.12.3.255?", "10.12.2.0/23", "10.12.2.0/24", "10.12.0.0/22", "10.12.2.0/22", "A", -0.2, 1.45,
         {"B": "M-GATE-CN-FRAG", "C": "M-GATE-CN-FRAG", "D": "M-GATE-CN-FRAG"},
         "512 addresses (2⁹) require 9 host bits → 32 - 9 = 23 prefix bits: 10.12.2.0/23."),
        ("Q117", "GATE Networks & TOC", "C-GATE-NET", "Networks, TOC & Logic",
         "[GATE 2024 CS1] Empty caches. Chronological order: (i) GET index, (ii) DNS query, (iii) GET image, (iv) TCP SYN:", "(iv), (ii), (iii), (i)", "(ii), (iv), (iii), (i)", "(ii), (iv), (i), (iii)", "(iv), (ii), (i), (iii)", "C", -0.5, 1.40,
         {"A": "M-GATE-CN-FRAG", "B": "M-GATE-CN-FRAG", "D": "M-GATE-CN-FRAG"},
         "DNS resolves IP first (ii), then TCP SYN (iv), then fetch index HTML (i), then embedded image (iii)."),
        ("Q118", "GATE Networks & TOC", "C-GATE-NET", "Networks, TOC & Logic",
         "[GATE 2025 CS2] Ethernet MTU 1500 B, IPv4 20 B header (no options). UDP payload 7488 B. Total fragments & last fragment size?", "5 fragments, 1488 bytes", "6 fragments, 88 bytes", "6 fragments, 108 bytes", "6 fragments, 116 bytes", "D", 0.8, 1.60,
         {"A": "M-GATE-CN-FRAG", "B": "M-GATE-CN-FRAG", "C": "M-GATE-CN-FRAG"},
         "IPv4 payload = 8 (UDP hdr) + 7488 = 7496 B. Five 1480 B chunks leave 96 B + 20 B IPv4 header = 116 B (6th fragment)."),
        ("Q119", "GATE Networks & TOC", "C-GATE-NET", "Networks, TOC & Logic",
         "[GATE 2025 CS2] Stop-and-Wait: 3000-bit frame, 2000 bps link, 100 ms propagation delay. Channel utilization (%)?", "88.23", "93.75", "85.44", "66.67", "A", 0.2, 1.50,
         {"B": "M-GATE-CN-FRAG", "C": "M-GATE-CN-FRAG", "D": "M-GATE-CN-FRAG"},
         "Tt = 3000/2000 = 1.5 s = 1500 ms; Tp = 100 ms. Efficiency = 1500 / (1500 + 200) = 88.235%."),
        ("Q120", "GATE Networks & TOC", "C-GATE-NET", "Networks, TOC & Logic",
         "[GATE 2025 CS1] CFG: S → aaB | Abb, A → a | aA, B → b | bB. Language L(G) accepted by G is:", "{a²bⁿ | n≥1} ∪ {aⁿb² | n≥1}", "{aⁿb²ⁿ | n≥1} ∪ {a²ⁿbⁿ | n≥1}", "{aⁿbⁿ | n≥1}", "{a²ⁿb²ⁿ | n≥1}", "A", -0.3, 1.45,
         {"B": "M-GATE-TOC-LOGIC", "C": "M-GATE-TOC-LOGIC", "D": "M-GATE-TOC-LOGIC"},
         "aaB generates a²b⁺ and Abb generates a⁺b²; their union is {a²bⁿ | n≥1} ∪ {aⁿb² | n≥1}."),
    ]

    def _infer_track(qid: str) -> str:
        num = int(qid[1:])
        if num <= 48:
            return "School Foundation"
        if num <= 72:
            return "Intermediate (Inter 11-12)"
        if num <= 96:
            return "B.Tech (Engineering)"
        return "GATE CS (2024 & 2025)"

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
                "track": _infer_track(qid),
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

        # Each student answers 45-60 questions across the 96-item bank
        k_items = rng.randint(45, min(60, len(questions)))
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
        "track",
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
