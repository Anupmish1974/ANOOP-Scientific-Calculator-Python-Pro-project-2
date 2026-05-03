import customtkinter as ctk
import math
import time
import operator
import re
import requests
from tkinter import messagebox

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# ─────────────────────────────────────────────
#  SAFE MATH EVALUATOR  (eval() ki jagah)
# ─────────────────────────────────────────────
class SafeCalculator:
    """
    eval() use nahi karta — sirf allowed math operations karta hai.
    User koi bhi dangerous code nahi chala sakta.
    """

    OPERATORS = {
        '+': operator.add,
        '-': operator.sub,
        '*': operator.mul,
        '/': operator.truediv,
        '%': operator.mod,
        '**': operator.pow,
    }

    def __init__(self):
        # Instance-level so Calculator can patch tan with _safe_tan at runtime
        self.FUNCTIONS = {
            'sqrt': math.sqrt,
            'sin':  math.sin,
            'cos':  math.cos,
            'tan':  math.tan,   # Calculator.__init__ replaces this with _safe_tan
            'log':  math.log10,
            'ln':   math.log,
            'exp':  math.exp,
            'abs':  abs,
        }

    CONSTANTS = {
        'pi': math.pi,
        'e':  math.e,
    }

    def evaluate(self, expr: str) -> float:
        """Main entry point — expression evaluate karo."""
        expr = expr.replace(' ', '')
        result, pos = self._parse_expr(expr, 0)
        if pos != len(expr):
            raise ValueError(f"Invalid syntax near: '{expr[pos:pos+6]}'")
        return result

    # ── recursive descent parser ──────────────────
    def _parse_expr(self, expr, pos):
        left, pos = self._parse_term(expr, pos)
        while pos < len(expr) and expr[pos] in ('+', '-'):
            op = expr[pos]
            pos += 1
            right, pos = self._parse_term(expr, pos)
            left = self.OPERATORS[op](left, right)
        return left, pos

    def _parse_term(self, expr, pos):
        left, pos = self._parse_power(expr, pos)
        while pos < len(expr):
            if expr[pos] in ('*', '/', '%'):
                op = expr[pos]
                pos += 1
                right, pos = self._parse_power(expr, pos)
                if op == '/' and right == 0:
                    raise ZeroDivisionError
                left = self.OPERATORS[op](left, right)
            # Implicit multiplication: sirf number/const ke baad '(' ho — 2(3+4), pi(2)
            # sin30 jaisi cheez allow nahi — function ke saath '(' zaroori hai
            elif expr[pos] == '(':
                right, pos = self._parse_power(expr, pos)
                left = left * right
            else:
                break
        return left, pos

    def _parse_power(self, expr, pos):
        base, pos = self._parse_unary(expr, pos)
        if pos < len(expr) - 1 and expr[pos:pos+2] == '**':
            pos += 2
            exp, pos = self._parse_power(expr, pos)  # recurse → right-associative
            base = base ** exp
        return base, pos

    def _parse_unary(self, expr, pos):
        if pos < len(expr) and expr[pos] == '-':
            val, pos = self._parse_unary(expr, pos + 1)  # recurse — handles -sin(30), --5
            return -val, pos
        return self._parse_primary(expr, pos)

    def _parse_primary(self, expr, pos):
        # Parentheses — implicit multiplication: 2(3+4) → 2*(3+4)
        if pos < len(expr) and expr[pos] == '(':
            val, pos = self._parse_expr(expr, pos + 1)
            if pos < len(expr) and expr[pos] == ')':
                pos += 1
            # implicit multiply: (2+3)(4+5) or 2(3+4) handled upstream
            return val, pos

        # Functions: longest match first (avoids 'ln' matching inside 'log')
        for fname in sorted(self.FUNCTIONS, key=len, reverse=True):
            if expr.startswith(fname + '(', pos):
                arg, pos = self._parse_expr(expr, pos + len(fname) + 1)
                if pos < len(expr) and expr[pos] == ')':
                    pos += 1
                return self.FUNCTIONS[fname](arg), pos

        # Constants: longest match first (so 'pi' not confused with 'p')
        for cname in sorted(self.CONSTANTS, key=len, reverse=True):
            if expr[pos:pos+len(cname)] == cname:
                pos += len(cname)
                # implicit multiply: pi(2) or e(3) — rare but handle cleanly
                return self.CONSTANTS[cname], pos

        # Number — guard against multiple decimals like 1.2.3
        if pos < len(expr) and expr[pos] in '0123456789.':
            start = pos
            dot_seen = False
            while pos < len(expr) and expr[pos] in '0123456789.':
                if expr[pos] == '.':
                    if dot_seen:
                        raise ValueError("Invalid number — multiple decimal points")
                    dot_seen = True
                pos += 1
            return float(expr[start:pos]), pos

        raise ValueError(f"Invalid expression near: '{expr[pos:pos+6]}'")


# ─────────────────────────────────────────────
#  MAIN CALCULATOR CLASS
# ─────────────────────────────────────────────
class Calculator(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Anoop PRO Calculator 🚀")
        self.geometry("520x980")

        self.expression = ""      # internal math expression
        self.display_expr = ""    # user-friendly display string
        self.display_var = ctk.StringVar(value="0")

        self.mode = "DEG"
        self.memory = 0.0

        self.calc = SafeCalculator()
        # _safe_tan handles undefined angles (90°, 270°…) in both DEG and RAD
        self.calc.FUNCTIONS["tan"] = self._safe_tan

        self.create_ui()
        self.bind_all("<Key>", self.keyboard_input)
        self.after(100, self.focus)

    # ────────────── UI ──────────────────────────
    def create_ui(self):
        # Top bar
        top = ctk.CTkFrame(self)
        top.pack(fill="x", pady=5)

        self.mode_label = ctk.CTkLabel(
            top, text="MODE: DEG",
            text_color="#00e5ff",
            font=("Arial", 14, "bold")
        )
        self.mode_label.pack(side="left", padx=10)

        ctk.CTkButton(top, text="RAD/DEG", width=80,
                      command=self.toggle_mode).pack(side="left", padx=5)
        ctk.CTkButton(top, text="Clear History", width=110,
                      command=self.clear_history).pack(side="left", padx=5)

        self.clock = ctk.CTkLabel(top, font=("Arial", 13))
        self.clock.pack(side="right", padx=10)
        self.update_clock()

        # Display
        self.display = ctk.CTkEntry(
            self,
            textvariable=self.display_var,
            height=80,
            font=("Arial", 34, "bold"),
            justify="right"
        )
        self.display.pack(fill="x", padx=10, pady=10)
        # Keyboard hamesha active rahe — display pe click karne par bhi
        self.display.bind("<FocusIn>", lambda e: self.focus())

        # Control row
        ctrl = ctk.CTkFrame(self)
        ctrl.pack(fill="x", padx=10, pady=(0, 5))
        for text, cmd in [
            ("C",  lambda: self.click("C")),
            ("⌫",  lambda: self.click("⌫")),
            ("M+", self.memory_add),
            ("MR", self.memory_recall),
            ("MC", self.memory_clear),
        ]:
            fg = "#ff1744" if text == "C" else None
            kw = {"fg_color": fg} if fg else {}
            ctk.CTkButton(ctrl, text=text, command=cmd, **kw).pack(
                side="left", expand=True, fill="x", padx=3)

        # History box
        self.history_box = ctk.CTkTextbox(self, height=90)
        self.history_box.pack(fill="x", padx=10, pady=5)
        self.history_box.insert("end", "─── History ───\n")
        self.history_box.configure(state="disabled")

        # Tabs
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(expand=True, fill="both", padx=10, pady=(0, 10))

        self.std  = self.tabs.add("Standard")
        self.sci  = self.tabs.add("Scientific")
        self.conv = self.tabs.add("Converter")
        self.curr = self.tabs.add("Currency")

        self.create_standard()
        self.create_scientific()
        self.create_converter()
        self.create_currency()

    # ── Standard tab ────────────────────────────
    def create_standard(self):
        buttons = [
            ['7', '8', '9', '/'],
            ['4', '5', '6', '*'],
            ['1', '2', '3', '-'],
            ['0', '.', '%', '+'],
            ['Even', 'Odd', '='],
        ]
        for r, row in enumerate(buttons):
            self.std.grid_rowconfigure(r, weight=1)
            col = 0
            for b in row:
                self.std.grid_columnconfigure(col, weight=1)
                if b == "=":
                    ctk.CTkButton(self.std, text="=", fg_color="#00bcd4",
                                  command=lambda: self.click("=")
                                  ).grid(row=r, column=col, columnspan=2,
                                         sticky="nsew", padx=5, pady=5)
                    col += 2
                else:
                    ctk.CTkButton(self.std, text=b,
                                  command=lambda x=b: self.click(x)
                                  ).grid(row=r, column=col,
                                         sticky="nsew", padx=5, pady=5)
                    col += 1

    # ── Scientific tab ───────────────────────────
    def create_scientific(self):
        sci = [
            ['sin', 'cos', 'tan', '√'],
            ['log', 'ln',  'exp', 'π'],
            ['e',   'x²',  'x³', 'mod'],
            ['(',   ')',   'abs', '='],
        ]
        for r, row in enumerate(sci):
            self.sci.grid_rowconfigure(r, weight=1)
            for c, b in enumerate(row):
                self.sci.grid_columnconfigure(c, weight=1)
                ctk.CTkButton(self.sci, text=b,
                              command=lambda x=b: self.click(x)
                              ).grid(row=r, column=c,
                                     sticky="nsew", padx=5, pady=5)

    # ── Converter tab ────────────────────────────
    def create_converter(self):
        """Length + Temperature + Weight conversions."""
        self.c_val = ctk.CTkEntry(self.conv, placeholder_text="Value")
        self.c_val.pack(pady=10, fill="x", padx=20)

        self.c_type = ctk.CTkOptionMenu(self.conv, values=[
            "Meter → KM",
            "KM → Meter",
            "Meter → Feet",
            "Feet → Meter",
            "°C → °F",
            "°F → °C",
            "KG → LB",
            "LB → KG",
        ])
        self.c_type.pack(pady=5)

        ctk.CTkButton(self.conv, text="Convert", command=self.convert).pack(pady=10)
        self.c_res = ctk.CTkLabel(self.conv, text="Result: —",
                                  font=("Arial", 16, "bold"))
        self.c_res.pack()

    def convert(self):
        raw = self.c_val.get().strip()
        if not raw:
            messagebox.showerror("Error", "Please enter a value")
            return
        try:
            v = float(raw)
        except ValueError:
            messagebox.showerror("Error", "Invalid number")
            return

        conversions = {
            "Meter → KM":  v / 1000,
            "KM → Meter":  v * 1000,
            "Meter → Feet": v * 3.28084,
            "Feet → Meter": v / 3.28084,
            "°C → °F":     (v * 9 / 5) + 32,
            "°F → °C":     (v - 32) * 5 / 9,
            "KG → LB":     v * 2.20462,
            "LB → KG":     v / 2.20462,
        }
        result = conversions.get(self.c_type.get(), 0)
        self.c_res.configure(text=f"Result: {round(result, 6)}")

    # ── Currency tab ─────────────────────────────
    def create_currency(self):
        self.cur_val = ctk.CTkEntry(self.curr, placeholder_text="Amount")
        self.cur_val.pack(pady=10, fill="x", padx=20)

        self.cur_from = ctk.CTkOptionMenu(self.curr,
                                          values=["USD", "INR", "EUR", "GBP", "AED"])
        self.cur_from.pack(pady=3)
        ctk.CTkLabel(self.curr, text="→ to →").pack()
        self.cur_to = ctk.CTkOptionMenu(self.curr,
                                        values=["INR", "USD", "EUR", "GBP", "AED"])
        self.cur_to.pack(pady=3)

        ctk.CTkButton(self.curr, text="Convert", command=self.currency).pack(pady=10)
        self.cur_res = ctk.CTkLabel(self.curr, text="Result: —",
                                    font=("Arial", 16, "bold"))
        self.cur_res.pack()
        self.cur_note = ctk.CTkLabel(self.curr, text="",
                                     font=("Arial", 11), text_color="gray")
        self.cur_note.pack()

    def currency(self):
        raw = self.cur_val.get().strip()
        if not raw:
            messagebox.showerror("Error", "Please enter an amount")
            return
        try:
            amt = float(raw)
        except ValueError:
            messagebox.showerror("Error", "Invalid amount")
            return

        from_cur = self.cur_from.get()
        to_cur   = self.cur_to.get()

        # Fallback rates (USD base) — used when internet unavailable
        fallback = {"USD": 1, "INR": 83.5, "EUR": 0.92, "GBP": 0.79, "AED": 3.67}
        note = ""
        try:
            data = requests.get(
                f"https://open.er-api.com/v6/latest/{from_cur}",
                timeout=5
            ).json()
            rate = data["rates"][to_cur]
            note = "Live rate ✓"
        except Exception:
            # Use fallback
            rate = fallback[to_cur] / fallback[from_cur]
            note = "⚠ Offline — approximate rate"

        result = amt * rate
        self.cur_res.configure(text=f"Result: {round(result, 2)} {to_cur}")
        self.cur_note.configure(text=note)

    # ── Memory ──────────────────────────────────
    def memory_add(self):
        if not self.expression:
            messagebox.showinfo("Memory", "Nothing to add — enter a value first")
            return
        try:
            self.memory += float(self._evaluate(self.expression))
            messagebox.showinfo("Memory", f"Memory = {round(self.memory, 6)}")
        except Exception as ex:
            messagebox.showerror("Error", f"Could not add to memory:\n{ex}")

    def memory_recall(self):
        # Show 5 not 5.0 when memory is a whole number
        val = str(int(self.memory)) if self.memory == int(self.memory) else str(self.memory)
        self.expression = val
        self.display_expr = val
        self.display_var.set(val)

    def memory_clear(self):
        self.memory = 0.0
        messagebox.showinfo("Memory", "Memory cleared")

    # ── Core logic ──────────────────────────────
    def toggle_mode(self):
        self.mode = "RAD" if self.mode == "DEG" else "DEG"
        self.mode_label.configure(text=f"MODE: {self.mode}")

    def _evaluate(self, expr: str) -> float:
        """
        Safe evaluation — no eval() anywhere.
        Trig functions automatically apply DEG/RAD conversion
        by directly overriding sin/cos/tan in the parser's
        function table before evaluation, then restoring them.
        """
        if self.mode == "DEG":
            orig_sin = self.calc.FUNCTIONS["sin"]
            orig_cos = self.calc.FUNCTIONS["cos"]
            orig_tan = self.calc.FUNCTIONS["tan"]

            self.calc.FUNCTIONS["sin"] = lambda x: math.sin(math.radians(x))
            self.calc.FUNCTIONS["cos"] = lambda x: math.cos(math.radians(x))
            self.calc.FUNCTIONS["tan"] = lambda x: self._safe_tan(math.radians(x))

            try:
                result = self.calc.evaluate(expr)
            finally:
                self.calc.FUNCTIONS["sin"] = orig_sin
                self.calc.FUNCTIONS["cos"] = orig_cos
                self.calc.FUNCTIONS["tan"] = orig_tan
        else:
            # RAD mode — _safe_tan already set in FUNCTIONS at init, no override needed
            result = self.calc.evaluate(expr)

        return result

    def _safe_tan(self, angle_rad):
        if abs(math.cos(angle_rad)) < 1e-10:
            raise ValueError("tan is undefined at this angle (90°, 270°…)")
        return math.tan(angle_rad)

    def add_history(self, text: str):
        self.history_box.configure(state="normal")
        self.history_box.insert("end", text + "\n")
        self.history_box.see("end")
        self.history_box.configure(state="disabled")

    def clear_history(self):
        self.history_box.configure(state="normal")
        self.history_box.delete("1.0", "end")
        self.history_box.insert("end", "─── History ───\n")
        self.history_box.configure(state="disabled")

    def click(self, b: str):
        try:
            if b == "=":
                if not self.expression:
                    return

                # Auto-close open brackets
                open_count = self.expression.count("(") - self.expression.count(")")
                self.expression  += ")" * open_count
                self.display_expr += ")" * open_count

                result = self._evaluate(self.expression)
                if isinstance(result, float) and result.is_integer():
                    result = int(result)
                else:
                    result = round(result, 8)

                self.add_history(f"{self.display_expr} = {result}")
                self.expression = self.display_expr = str(result)

            elif b == "C":
                self.expression = self.display_expr = ""

            elif b == "⌫":
                # Multi-char token backspace mapping (display → expression chars to remove)
                multi = {"²": 3, "³": 3, "^": 2}  # display char → expression chars to strip
                if self.display_expr:
                    last_disp = self.display_expr[-1]
                    expr_chars = multi.get(last_disp, 1)
                    self.expression  = self.expression[:-expr_chars]
                    self.display_expr = self.display_expr[:-1]

            elif b in ("Even", "Odd"):
                if not self.expression:
                    return
                num = int(self._evaluate(self.expression))
                label = "Even" if num % 2 == 0 else "Odd"
                self.display_var.set(f"{num} is {label}")
                self.add_history(f"{num} is {label}")
                return

            # ── Scientific buttons ──
            elif b == "π":
                self.expression += "pi";        self.display_expr += "π"
            elif b == "e":
                self.expression += "e";         self.display_expr += "e"
            elif b == "√":
                self.expression += "sqrt(";     self.display_expr += "√("
            elif b == "sin":
                self.expression += "sin(";      self.display_expr += "sin("
            elif b == "cos":
                self.expression += "cos(";      self.display_expr += "cos("
            elif b == "tan":
                self.expression += "tan(";      self.display_expr += "tan("
            elif b == "log":
                self.expression += "log(";      self.display_expr += "log("
            elif b == "ln":
                self.expression += "ln(";       self.display_expr += "ln("
            elif b == "exp":
                self.expression += "exp(";      self.display_expr += "exp("
            elif b == "abs":
                self.expression += "abs(";      self.display_expr += "abs("
            elif b == "x²":
                self.expression += "**2";       self.display_expr += "²"
            elif b == "x³":
                self.expression += "**3";       self.display_expr += "³"
            elif b == "^":
                self.expression += "**";        self.display_expr += "^"
            elif b == "mod":
                self.expression += "%";         self.display_expr += "%"
            else:
                # Guard: agar '.' type ho raha hai, check karo current number mein already '.' hai ya nahi
                if str(b) == '.':
                    parts = re.split(r'[\+\-\*/%\(\)]', self.expression)
                    last = parts[-1] if parts else ''
                    if '.' in last:
                        return
                self.expression  += str(b)
                self.display_expr += str(b)

            self.display_var.set(self.display_expr or "0")

        except ZeroDivisionError:
            self.display_var.set("Cannot divide by zero")
            self.expression = self.display_expr = ""

        except ValueError as e:
            self.display_var.set(str(e) if str(e) else "Undefined")
            self.expression = self.display_expr = ""

        except Exception as e:
            # Show the real error so bugs are visible — helpful for debugging
            self.display_var.set("Error")
            self.expression = self.display_expr = ""
            print(f"[Calculator Error] {type(e).__name__}: {e}")

    def keyboard_input(self, event):
        key = (event.char or "").lower()
        sym = event.keysym

        # Enter (main) + KP_Enter (numpad Enter) — dono = calculate
        if sym in ("Return", "KP_Enter"):   self.click("=")
        elif sym == "BackSpace":            self.click("⌫")
        elif sym == "Escape":               self.click("C")

        # Parentheses — sirf parenleft/parenright (Shift+9 / Shift+0)
        elif sym == "parenleft":  self.click("(")
        elif sym == "parenright": self.click(")")

        # ^ — general power operator (2^8, 3^4, etc.)
        elif sym == "asciicircum" or key == "^": self.click("^")

        # Digits and basic operators
        elif key in "0123456789+-*/%.":     self.click(key)

        # Numpad digits
        elif sym in ("KP_0","KP_1","KP_2","KP_3","KP_4",
                     "KP_5","KP_6","KP_7","KP_8","KP_9"):
            self.click(sym[-1])

        # Numpad operators
        elif sym == "KP_Add":      self.click("+")
        elif sym == "KP_Subtract": self.click("-")
        elif sym == "KP_Multiply": self.click("*")
        elif sym == "KP_Divide":   self.click("/")
        elif sym == "KP_Decimal":  self.click(".")

        # Shortcut keys
        elif key == "p": self.click("π")
        elif key == "s": self.click("sin")
        elif key == "c": self.click("cos")
        elif key == "t": self.click("tan")
        elif key == "l": self.click("log")
        elif key == "e": self.click("e")

    def update_clock(self):
        self.clock.configure(text=time.strftime("%H:%M:%S"))
        self.after(1000, self.update_clock)


if __name__ == "__main__":
    app = Calculator()
    app.mainloop()