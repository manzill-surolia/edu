<!-- S4.6 · A boilerplate agent that hooks keep in bounds
The team's request for one more Depot module and its command. Two things fill in its blanks:
agent/boilerplate.py, whose request() takes the values from demo/boilerplate_replies.py and stops when one is
missing, and the /new-module skill in Claude Code, from the words typed after the command.
request() cuts off this comment, and /new-module takes only the last two lines, so Claude never sees it.
The blanks: $module is the new file in shop/, $function its function and arguments, $purpose what it is for,
$pattern the old module to copy, and $command the name of the new command in run.py. -->
Add $module with $function, $purpose.
Follow the pattern of $pattern, then add a '$command' command for it to run.py.
