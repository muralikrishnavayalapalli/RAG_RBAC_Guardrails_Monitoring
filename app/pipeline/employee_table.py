"""Exact answers about all employees: counts, averages, totals, top lists and filters.

The search reads only three pieces of text, so it can never count 100 employees. Here Python
does the calculation and no AI is used. Every word of the question must be understood;
otherwise the result is None and the question takes the normal way through the search.
"""
import re
from dataclasses import dataclass, field
from statistics import mean, median

EMPLOYEE_FILE = "hr_data.csv"
EMPLOYEE_SOURCE = f"hr/{EMPLOYEE_FILE}"  # the full path: a file with the same name in another folder is not trusted
MAX_ROWS = 25

# column -> (name in the answer, words in the question)
COLUMNS = {
    "salary": ("salary", r"salary|salaries|pay|paid|earns?|earning|earnings|compensation|ctc|wages?"),
    "leave_balance": (
        "leave balance",
        r"leave balances?|(?:remaining|available|unused) leaves?(?: days)?|leaves? (?:days )?(?:left|remaining|available)",
    ),
    "leaves_taken": ("leaves taken", r"leaves? (?:days )?(?:(?:have|has|were|was) (?:been )?)?(?:taken|used)|(?:taken|used) leaves?"),
    "attendance_pct": ("attendance", r"attendance(?: percentage| percent| rate)?"),
    "performance_rating": ("performance rating", r"(?:performance )?ratings?|performers?|performance"),
}
GROUPS = {
    "department": r"departments?|depts?|teams?",
    "location": r"locations?|city|cities|offices?",
    "role": r"roles?|job titles?|positions?|designations?",
}
OTHER_NAMES = {
    "location": {"bangalore": "Bengaluru", "bombay": "Mumbai", "madras": "Chennai", "calcutta": "Kolkata"},
    "department": {"human resources": "HR", "tech": "Technology", "qa": "Quality Assurance"},
}
# These department names are also everyday words, so "department" or "team" must follow.
UNCLEAR_NAMES = {"data", "business", "product", "design", "risk"}

HIGHEST = r"highest|maximum|max|top|best|most|largest|biggest"
LOWEST = r"lowest|minimum|min|least|fewest|smallest|worst"
COMPARISONS = {
    ">": r"(?:more|greater|higher|better) than|above|over|exceeding",
    "<": r"(?:less|lower|fewer|worse) than|below|under",
    ">=": r"at least|minimum(?: of)?",
    "<=": r"at most|maximum(?: of)?|up to",
}
CHECKS = {
    ">": lambda value, limit: value > limit, "<": lambda value, limit: value < limit,
    ">=": lambda value, limit: value >= limit, "<=": lambda value, limit: value <= limit,
    "=": lambda value, limit: value == limit,
}
IN_WORDS = {">": "above", "<": "below", ">=": "at least", "<=": "at most", "=": ""}
PEOPLE = r"employees?|people|persons?|staff|members?|colleagues"
SMALL_WORDS = set(
    "a an the of in at from for by with and or to is are was were do does did we i our us have has had there "
    "that which who whose what their them they give get find show list display compare "
    "name names all every everyone company organization finsolve department team city location office role record records "
    "work works working worked based located currently now total overall each per".split()
)
NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


@dataclass
class Query:
    operation: str = ""  # count, average, median, sum, highest, lowest, list, values
    column: str = ""
    group: str = ""
    top: int = 1
    order: str = ""  # highest or lowest group first
    names: dict = field(default_factory=dict)  # {"department": ["Finance"]}
    limits: list = field(default_factory=list)  # [("salary", ">", 1500000.0)]


def read_employees(docs: list) -> list:
    """The employee records inside the documents that this role may read."""
    employees = {}
    for doc in docs:
        if (doc.metadata or {}).get("source") != EMPLOYEE_SOURCE:
            continue
        row = dict(line.split(": ", 1) for line in doc.page_content.splitlines() if ": " in line)
        try:
            for column in COLUMNS:
                row[column] = float(row[column])
            row["joined"] = float(row["date_of_joining"][:4])
            if not all(row.get(name) for name in ("employee_id", "full_name", *GROUPS)):
                raise ValueError("a column is missing")
        except (KeyError, ValueError):
            return []  # an incomplete table would give wrong totals
        employees[row["employee_id"]] = row
    return list(employees.values())


def understand(question: str, employees: list) -> Query | None:
    """Translate the question. Understood parts are cut out; if a word is left over, give up."""
    query = Query()
    asks_which = False
    text = _simple_text(question)

    def cut(pattern: str, replacement: str = " "):
        nonlocal text
        match = re.search(rf"(?<!\S)(?:{pattern})(?!\S)", text)
        if match:
            text = " ".join(f"{text[:match.start()]} {replacement} {text[match.end():]}".split())
        return match

    if re.search(rf"\b(?:{HIGHEST}|{LOWEST}) \d+ ?(?:%|percent)", question.lower()):
        return None  # "top 10%" is not "top 10"
    cut(r"(?:please )?(?:can|could) you|i want to (?:know|see)")
    cut(r"tell me|please")
    cut(r"(?:show|give) me", "show")

    # 1. "by department", "in each city", "which department has ..."
    for name, words in GROUPS.items():
        if cut(rf"how many (?:different )?(?:{words})(?: do we have| are there| does (?:the|our) company have)?"):
            query.operation, query.group = "values", name
        elif match := cut(rf"(?:in |for |of )?(?:by|per|each|every|which|what|across(?: all)?|all) (?:the )?(?:{words})") or cut(rf"(?:{words}) wise"):
            if query.group:
                return None
            query.group = name
            asks_which = "which " in match[0] or "what " in match[0]

    # 2. Names that exist in the data. Longer names first: "HR Manager" before "HR".
    names = [(row[name].lower(), name, row[name]) for row in employees for name in GROUPS]
    names += [(other, name, real) for name, others in OTHER_NAMES.items() for other, real in others.items()]
    for words, name, real in sorted(set(names), key=lambda item: -len(item[0])):
        pattern = re.escape(words)
        if name == "role":
            pattern += "s?"
        elif name == "department" and words in UNCLEAR_NAMES:
            pattern += r" (?:department|team)"
        while cut(pattern):
            if real not in query.names.setdefault(name, []):
                query.names[name].append(real)

    # 3. "joined after 2020"
    joined = r"(?:who |that )?(?:have |has |were |was )?(?:joined|hired|started)(?: (?:us|the company))?"
    if match := cut(rf"{joined} (?:between|from) (\d{{4}}) (?:and|to) (\d{{4}})"):
        query.limits += [("joined", ">=", float(match[1])), ("joined", "<=", float(match[2]))]
    elif match := cut(rf"{joined} (in|during|after|since|before) (\d{{4}})"):
        sign = {"in": "=", "during": "=", "after": ">", "since": ">=", "before": "<"}[match[1]]
        query.limits.append(("joined", sign, float(match[2])))

    # 4. Columns become "@salary", then "@salary above 1500000" becomes a limit.
    for column, (_label, words) in COLUMNS.items():
        while cut(words, f"@{column}"):
            pass
    number, col = r"(\d+(?:\.\d+)?)", r"@(\w+)"
    link = r"(?: (?:is|are|was|of|a|an|score))*"
    while match := cut(rf"{col}{link} between {number} (?:and|to) {number}"):
        query.limits += [(match[1], ">=", float(match[2])), (match[1], "<=", float(match[3]))]
    while match := cut(rf"{col}{link} {number} (?:or|and) (above|more|higher|better|below|less|lower)"):
        query.limits.append((match[1], "<=" if match[3] in {"below", "less", "lower"} else ">=", float(match[2])))
    for sign, words in COMPARISONS.items():
        while match := cut(rf"{col}{link} (?:{words}) {number}"):
            query.limits.append((match[1], sign, float(match[2])))
        while match := cut(rf"(?:{words}) {number}(?: days)?(?: of| in)? {col}"):
            query.limits.append((match[2], sign, float(match[1])))
    while match := cut(rf"{col}{link} {number}"):
        query.limits.append((match[1], "=", float(match[2])))

    # 5. What to calculate
    headcount = bool(re.search(r"\bheadcount|employee count\b", text))
    how_many = bool(cut(r"how many|(?:total )?(?:number|count) of|count|headcount|employee count"))
    average, middle = bool(cut(r"on average|average|mean|avg")), bool(cut("median"))
    if match := cut(rf"({HIGHEST}|{LOWEST}) (\d+)") or cut(rf"(\d+) ({HIGHEST}|{LOWEST})"):
        word, top = sorted(match.groups(), key=str.isdigit)
        query.order = "highest" if re.fullmatch(HIGHEST, word) else "lowest"
        query.top = int(top)
    elif match := cut(rf"{HIGHEST}|{LOWEST}"):
        query.order = "highest" if re.fullmatch(HIGHEST, match[0]) else "lowest"
    if query.order:  # "top 3 lowest paid"
        if match := cut(rf"{HIGHEST}|{LOWEST}"):
            query.order = "highest" if re.fullmatch(HIGHEST, match[0]) else "lowest"
    total = "total" in text.split() or bool(cut("sum"))
    about_people = bool(re.search(rf"\b(?:{PEOPLE}|who|everyone)\b", text)) or "role" in query.names or headcount
    about_people |= bool(re.search(r"\bwork(?:s|ing)?\b", text)) or any(item[0] == "joined" for item in query.limits)
    columns = list(dict.fromkeys(re.findall(r"@(\w+)", text)))

    left_over = set(re.sub(rf"@\w+|\b(?:{PEOPLE})\b", " ", text).split()) - SMALL_WORDS
    if left_over or len(columns) > 1 or ("or" in text.split() and len(query.names) + len(query.limits) > 1):
        return None
    query.column = columns[0] if columns else ""
    specific = bool(query.names or query.limits or query.group or about_people)
    if not specific and (query.column.startswith("leave") or (query.order and query.column != "salary")):
        return None  # "What is the minimum attendance?" is probably about the policy
    if query.group and query.top > 1:
        return None

    if query.operation == "values":
        return query if not (query.names or query.limits or query.column) else None
    if average or middle:
        query.operation = "average" if average else "median"
        return query if query.column and not (average and middle) and (query.group or not query.order) else None
    if how_many or (total and not query.column) or (query.group and not query.column):
        if query.column and not about_people and not query.order:
            query.operation = "sum"  # "how many leaves were taken"
            return query
        query.operation = "count"
        return query if (about_people or query.group) and not query.column and (query.group or not query.order) else None
    if total and query.column:
        query.operation = "sum"
        return query if query.group or not query.order else None
    if query.order and asks_which:
        query.operation = "average"  # "which department has the best attendance"
        return query if query.column else None
    if query.order:
        query.operation = query.order
        return query if query.column and query.top >= 1 else None
    if query.group:
        query.operation = "average"  # "salary by department"
        return query
    words = set(text.split())
    if "compare" in words and query.column:
        query.operation = "average"
        return query if any(len(values) > 1 for values in query.names.values()) else None
    query.operation = "list"
    asks_for_list = words & {"list", "show", "who", "which", "give", "find", "get", "display", "name", "names"} or re.match(PEOPLE, text)
    if words & {"do", "does", "did"} or not (asks_for_list and about_people or query.column):
        return None  # "What does HR do for employees?"
    if not query.column:
        query.column = next((column for column, _sign, _limit in query.limits if column != "joined"), "")
    return query if query.names or query.limits else None


def _simple_text(question: str) -> str:
    text = question.lower().replace("’", "'").replace("'s", "").replace("₹", " ")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"[^\w\s.]|\.(?!\d)|(?<!\d)\.", " ", text)
    text = re.sub(r"\b(?:rs|inr|percent|pct)\b(?= ?\d)|(?<=\d) ?(?:rupees|percent|pct|stars?)\b", " ", text)
    for unit, size in ((r"crores?|cr", 10_000_000), (r"lakhs?|lacs?|lpa", 100_000), (r"thousand|k", 1000)):
        # "between 10 and 15 lakh": both numbers are lakhs
        text = re.sub(rf"(\d+(?:\.\d+)?) (and|to) (\d+(?:\.\d+)?) ?(?:{unit})\b",
                      lambda m, size=size: f"{float(m[1]) * size:.0f} {m[2]} {float(m[3]) * size:.0f}", text)
        text = re.sub(rf"(\d+(?:\.\d+)?) ?(?:{unit})\b", lambda m, size=size: f"{float(m[1]) * size:.0f}", text)
    return " ".join(str(NUMBER_WORDS.get(word, word)) for word in text.split())


def _rupees(value: float) -> str:
    """1201969.11 -> ₹12,01,969.11"""
    whole, decimals = f"{value:.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    while len(head) > 2:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"₹{head + ',' if head else ''}{tail}" + ("" if decimals == "00" else f".{decimals}")


def _show(column: str, value: float) -> str:
    if column == "salary":
        return _rupees(value)
    return f"{value:.2f}".rstrip("0").rstrip(".") + ("%" if column == "attendance_pct" else "")


def _table(headings: list, rows: list) -> str:
    lines = [headings, ["---"] * len(headings), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def _filter_words(query: Query) -> str:
    parts = [f"{name}: {' or '.join(values)}" for name, values in query.names.items()]
    for column, sign, limit in query.limits:
        name = "joining year" if column == "joined" else COLUMNS[column][0]
        value = f"{limit:.0f}" if column == "joined" else _show(column, limit)
        words = IN_WORDS[sign]
        if column == "joined":
            words = {">": "after", "<": "before", ">=": "from", "<=": "to"}.get(sign, "")
        parts.append(" ".join(f"{name} {words} {value}".split()))
    return ", ".join(parts)


def _people(count: int) -> str:
    return "1 employee" if count == 1 else f"{count} employees"


def calculate(query: Query, employees: list) -> str:
    """The answer in Markdown."""
    found = [
        row for row in employees
        if all(row[name] in values for name, values in query.names.items())
        and all(CHECKS[sign](row[column], limit) for column, sign, limit in query.limits)
    ]
    where = _filter_words(query)
    suffix = f" ({where})" if where else ""
    if not found:
        return f"No employee matches this question{suffix}. [1]"

    column, operation = query.column, query.operation
    label = COLUMNS[column][0] if column else ""
    if operation == "values":
        values = sorted({row[query.group] for row in found})
        return f"There are **{len(values)}** different {query.group}s: {', '.join(values)}. [1]"

    # "Compare Finance and Sales": one line for each
    several = [name for name, values in query.names.items() if len(values) > 1]
    group = query.group or (several[0] if len(several) == 1 and operation != "list" and query.top == 1 else "")

    def value_of(rows: list) -> float:
        if operation == "count":
            return len(rows)
        function = {"average": mean, "median": median, "sum": sum, "highest": max, "lowest": min}[operation]
        return function([row[column] for row in rows])

    title = {"average": f"Average {label}", "median": f"Median {label}", "sum": f"Total {label}",
             "highest": f"Highest {label}", "lowest": f"Lowest {label}"}.get(operation, "")
    if group:
        groups = {}
        for row in found:
            groups.setdefault(row[group], []).append(row)
        lowest_first = query.order == "lowest"
        ranking = sorted(groups.items(), key=lambda item: (value_of(item[1]) * (1 if lowest_first else -1), item[0]))
        if operation == "count":
            table = _table([group.title(), "Employees"], [[name, len(rows)] for name, rows in ranking])
            return f"Total: **{_people(len(found))}**{suffix}. [1]\n\n{table}"
        rows = [[name, _show(column, value_of(rows)), len(rows)] for name, rows in ranking]
        return f"{title} by {group}{suffix}. [1]\n\n{_table([group.title(), title, 'Employees'], rows)}"

    if operation == "count":
        return f"There {'is' if len(found) == 1 else 'are'} **{_people(len(found))}**{suffix}. [1]"
    if operation in {"average", "median", "sum"}:
        return f"{title}: **{_show(column, value_of(found))}**, from {_people(len(found))}{suffix}. [1]"

    def people_table(rows: list, with_column: str) -> str:
        headings = ["Name", "Employee ID", "Role", "Department", "Location"]
        cells = [[row["full_name"], row["employee_id"], row["role"], row["department"], row["location"]] for row in rows[:MAX_ROWS]]
        if with_column:
            headings.append(COLUMNS[with_column][0].capitalize())
            cells = [line + [_show(with_column, row[with_column])] for line, row in zip(cells, rows)]
        more = f"\n\nThe first {MAX_ROWS} of {len(rows)} are shown." if len(rows) > MAX_ROWS else ""
        return _table(headings, cells) + more

    if operation == "list":
        ordered = sorted(found, key=lambda row: (row["full_name"], row["employee_id"]))
        return f"**{_people(len(found))}**{suffix}. [1]\n\n{people_table(ordered, column)}"

    ranking = sorted(found, key=lambda row: row[column], reverse=operation == "highest")
    last_value = ranking[min(query.top, len(ranking)) - 1][column]
    winners = [row for row in ranking if CHECKS[">=" if operation == "highest" else "<="](row[column], last_value)]
    if query.top == 1:
        start = f"{title}: **{_show(column, last_value)}**{suffix}, {_people(len(winners))}. [1]"
    else:
        same = f" {len(winners)} are listed because some have the same value." if len(winners) > query.top else ""
        start = f"{title}, top {query.top}{suffix}.{same} [1]"
    return f"{start}\n\n{people_table(winners, column)}"


def answer_from_table(question: str, docs: list):
    """(answer, sources) with exact numbers, or None if the search should answer."""
    employees = read_employees(docs)
    query = understand(question, employees) if employees else None
    if query is None:
        return None
    answer = calculate(query, employees)
    source = {
        "number": 1,
        "file_name": EMPLOYEE_FILE,
        "title": "Employee records",
        "department": "HR",
        "section_heading": f"Calculated from all {len(employees)} records",
        "document_date": None,
        "passage": f"Calculation: {' '.join(part for part in (query.operation, COLUMNS[query.column][0] if query.column else '', f'by {query.group}' if query.group else '') if part)}\n"
                   f"Filter: {_filter_words(query) or 'none'}",
    }
    return answer, [source]
