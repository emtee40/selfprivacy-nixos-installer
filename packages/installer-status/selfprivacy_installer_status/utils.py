import sys
import termios
import copy

stdin = sys.stdin.fileno()
term_original_mode = termios.tcgetattr(stdin)


def clear_screen():
    print("\033c", end="")


def format_link(string: str):
    BLUE = "\033[94m"
    CLEAR = "\033[0m"
    return f"{BLUE}{string}{CLEAR}"


def hide_echo():
    mode = copy.deepcopy(term_original_mode)
    mode[3] = mode[3] & ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)
    termios.tcsetattr(stdin, termios.TCSAFLUSH, mode)


def show_echo():
    termios.tcsetattr(stdin, termios.TCSAFLUSH, term_original_mode)


def installer_input(string: str):
    show_echo()
    r = input(string)
    hide_echo()
    return r
