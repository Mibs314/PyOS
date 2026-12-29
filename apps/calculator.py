import ast
import operator
import tkinter as tk

import customtkinter as ctk


from _theme_sync import init_theme, sync_live_theme

# 1. Apply saved appearance mode & accent color before creating widgets
init_theme()


existing_root = tk._default_root
run_standalone = existing_root is None
root = ctk.CTk() if run_standalone else ctk.CTkToplevel(existing_root)
root.title("Calculator")
sync_live_theme(root)
root.resizable(False, False)

title_font = ctk.CTkFont(family="Segoe UI", size=20, weight="bold")
display_font = ctk.CTkFont(family="Segoe UI", size=28)
button_font = ctk.CTkFont(family="Segoe UI", size=18)

ctk.CTkLabel(root, text="Calculator", font=title_font).grid(
	row=0, column=0, columnspan=4, padx=12, pady=(14, 8), sticky="w"
)

display_var = tk.StringVar(value="")
display = ctk.CTkEntry(
	root,
	textvariable=display_var,
	font=display_font,
	justify="right",
	width=320,
	height=58,
	state="readonly",
)
display.grid(row=1, column=0, columnspan=4, padx=12, pady=(0, 12), sticky="ew")


def append_value(value):
	if display_var.get() == "Error":
		display_var.set("")
	display_var.set(display_var.get() + value)


def clear_display():
	display_var.set("")


def backspace():
	if display_var.get() == "Error":
		clear_display()
	else:
		display_var.set(display_var.get()[:-1])


def evaluate_expression(node):
	binary_operators = {
		ast.Add: operator.add,
		ast.Sub: operator.sub,
		ast.Mult: operator.mul,
		ast.Div: operator.truediv,
		ast.Mod: operator.mod,
	}
	unary_operators = {ast.UAdd: operator.pos, ast.USub: operator.neg}

	if isinstance(node, ast.Expression):
		return evaluate_expression(node.body)
	if isinstance(node, ast.Constant) and type(node.value) in (int, float):
		return node.value
	if isinstance(node, ast.BinOp) and type(node.op) in binary_operators:
		left = evaluate_expression(node.left)
		right = evaluate_expression(node.right)
		return binary_operators[type(node.op)](left, right)
	if isinstance(node, ast.UnaryOp) and type(node.op) in unary_operators:
		return unary_operators[type(node.op)](evaluate_expression(node.operand))
	raise ValueError("Invalid expression")


def calculate():
	expression = display_var.get().replace("×", "*").replace("÷", "/")
	if not expression:
		return
	try:
		result = evaluate_expression(ast.parse(expression, mode="eval"))
		display_var.set(str(result))
	except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError):
		display_var.set("Error")


def handle_key(event):
	if event.char in "0123456789.+-%()":
		append_value(event.char)
	elif event.char == "*":
		append_value("×")
	elif event.char == "/":
		append_value("÷")
	elif event.keysym in ("Return", "KP_Enter"):
		calculate()
	elif event.keysym == "BackSpace":
		backspace()
	elif event.keysym == "Escape":
		clear_display()


buttons = [
	("C", 2, 0, clear_display),
	("⌫", 2, 1, backspace),
	("(", 2, 2, lambda: append_value("(")),
	(")", 2, 3, lambda: append_value(")")),
	("7", 3, 0, lambda: append_value("7")),
	("8", 3, 1, lambda: append_value("8")),
	("9", 3, 2, lambda: append_value("9")),
	("÷", 3, 3, lambda: append_value("÷")),
	("4", 4, 0, lambda: append_value("4")),
	("5", 4, 1, lambda: append_value("5")),
	("6", 4, 2, lambda: append_value("6")),
	("×", 4, 3, lambda: append_value("×")),
	("1", 5, 0, lambda: append_value("1")),
	("2", 5, 1, lambda: append_value("2")),
	("3", 5, 2, lambda: append_value("3")),
	("−", 5, 3, lambda: append_value("-")),
	("%", 6, 0, lambda: append_value("%")),
	("0", 6, 1, lambda: append_value("0")),
	(".", 6, 2, lambda: append_value(".")),
	("+", 6, 3, lambda: append_value("+")),
]

for text, row, column, command in buttons:
	ctk.CTkButton(
		root,
		text=text,
		command=command,
		font=button_font,
		width=70,
		height=52,
		corner_radius=8,
	).grid(row=row, column=column, padx=5, pady=5, sticky="nsew")

ctk.CTkButton(
	root,
	text="=",
	command=calculate,
	font=button_font,
	width=70,
	height=52,
	corner_radius=8,
).grid(row=7, column=0, columnspan=4, padx=5, pady=(5, 12), sticky="ew")

root.bind("<Key>", handle_key)
if run_standalone:
	root.mainloop()
