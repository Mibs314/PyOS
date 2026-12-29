import ast
import codeop
import contextlib
import io
import os
import shlex
import subprocess
import threading
from pathlib import Path
import tkinter as tk

import customtkinter as ctk


class PythonTerminal:
	def __init__(self, window):
		from _theme_sync import init_theme, sync_live_theme
		
		# 1. Apply saved appearance mode & accent color before creating widgets
		init_theme()
		self.window = window
		self.window.title("Python Terminal")
		sync_live_theme(self.window)
		self.window.geometry("850x550")
		self.window.minsize(600, 350)
		self.window.after(500, lambda: self.window.state("zoomed"))
		self.cwd = Path.cwd()
		self.python_mode = False
		self.python_globals = {"__name__": "__main__"}
		self.python_buffer = ""

		title_font = ctk.CTkFont(family="Segoe UI", size=20, weight="bold")
		body_font = ctk.CTkFont(family="Segoe UI", size=14)
		terminal_font = ctk.CTkFont(family="Consolas", size=13)

		self.title_label = ctk.CTkLabel(
			self.window, text="Python Terminal", font=title_font
		)
		self.title_label.pack(pady=10)

		self.output_label = ctk.CTkLabel(
			self.window, text="Terminal output:", font=body_font
		)
		self.output_label.pack(pady=5, padx=10, anchor="w")

		self.output = ctk.CTkTextbox(
			self.window, font=terminal_font, wrap="word"
		)
		self.output.pack(fill="both", expand=True, padx=10, pady=5)
		self.output.configure(state="disabled")

		self.prompt = ctk.CTkLabel(
			self.window, text=self._prompt(), anchor="w", font=body_font
		)
		self.prompt.pack(fill="x", padx=10, pady=5)
		self.entry = ctk.CTkEntry(
			self.window,
			font=body_font,
			placeholder_text="Type a command and press Enter",
		)
		self.entry.pack(fill="x", padx=10, pady=(0, 10))
		self.entry.bind("<Return>", self._submit)
		self.entry.focus_set()
		self.window.protocol("WM_DELETE_WINDOW", self.window.destroy)
		self._write("Python Terminal — type 'help' for built-ins. Use 'python' to enter Python mode.\n")

	def _prompt(self):
		if self.python_mode:
			return "... " if self.python_buffer else ">>> "
		return f"{self.cwd}> "

	def _write(self, text):
		self.output.configure(state="normal")
		self.output.insert("end", text)
		self.output.see("end")
		self.output.configure(state="disabled")

	def _refresh_prompt(self):
		self.prompt.configure(text=self._prompt())

	def _submit(self, _event=None):
		command = self.entry.get()
		self.entry.delete(0, "end")
		self._write(f"{self._prompt()}{command}\n")
		if self.python_mode:
			self._run_python(command)
		else:
			self._run_command(command)
		self._refresh_prompt()
		return "break"

	def _run_command(self, command):
		if not command.strip():
			return
		try:
			parts = shlex.split(command, posix=os.name != "nt")
		except ValueError as error:
			self._write(f"{error}\n")
			return

		name = parts[0].lower()
		if name == "help":
			self._write(
				"Built-ins: help, pwd, cd <directory>, clear, python, exit\n"
				"Other commands are passed to your system shell.\n"
			)
		elif name == "pwd":
			self._write(f"{self.cwd}\n")
		elif name == "cd":
			destination = "~" if len(parts) == 1 else parts[1]
			try:
				target = Path(destination).expanduser()
				if not target.is_absolute():
					target = self.cwd / target
				self.cwd = target.resolve(strict=True)
				if not self.cwd.is_dir():
					raise NotADirectoryError(str(self.cwd))
			except (OSError, RuntimeError) as error:
				self._write(f"cd: {error}\n")
		elif name == "clear":
			self.output.configure(state="normal")
			self.output.delete("1.0", "end")
			self.output.configure(state="disabled")
		elif name == "python":
			self.python_mode = True
			self._write("Python interactive mode. Type exit() to return to the shell.\n")
		elif name in ("exit", "quit"):
			self.window.destroy()
			return
		else:
			threading.Thread(target=self._run_shell, args=(command,), daemon=True).start()

	def _run_shell(self, command):
		try:
			result = subprocess.run(
				command,
				cwd=self.cwd,
				shell=True,
				capture_output=True,
				text=True,
				errors="replace",
				timeout=60,
			)
			output = result.stdout + result.stderr
			if result.returncode and not output:
				output = f"Command exited with status {result.returncode}.\n"
			if output:
				self.window.after(0, lambda text=output: self._write(text))
		except subprocess.TimeoutExpired:
			self.window.after(0, lambda: self._write("Command timed out after 60 seconds.\n"))
		except OSError as error:
			self.window.after(
				0, lambda error=error: self._write(f"Could not run command: {error}\n")
			)

	def _run_python(self, command):
		if command.strip() in ("exit()", "quit()"):
			self.python_mode = False
			self.python_buffer = ""
			self._write("Returned to system shell.\n")
			return

		self.python_buffer += command + "\n"
		try:
			compiled = codeop.compile_command(self.python_buffer, symbol="exec")
		except (SyntaxError, OverflowError, ValueError) as error:
			self._write(f"{type(error).__name__}: {error}\n")
			self.python_buffer = ""
			return
		if compiled is None:
			return

		source = self.python_buffer
		self.python_buffer = ""
		captured = io.StringIO()
		try:
			with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
				expression = ast.parse(source, mode="exec")
				if len(expression.body) == 1 and isinstance(expression.body[0], ast.Expr):
					value = eval(
						compile(
							ast.Expression(expression.body[0].value),
							"<terminal>",
							"eval",
						),
						self.python_globals,
					)
					if value is not None:
						print(repr(value))
				else:
					exec(compiled, self.python_globals)
		except Exception as error:
			print(f"{type(error).__name__}: {error}", file=captured)
		result = captured.getvalue()
		if result:
			self._write(result if result.endswith("\n") else result + "\n")


def main():
	master = tk._default_root
	if master is None:
		window = ctk.CTk()
		PythonTerminal(window)
		window.mainloop()
	else:
		PythonTerminal(ctk.CTkToplevel(master))


if __name__ == "__main__":
	main()