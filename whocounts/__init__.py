"""WhoCounts — can your data support the cohort you just built?

Every care-gap outreach list starts with a definition: "members with diabetes
who have not had an A1c this year." Somebody writes that definition as SQL, a
list of names comes out, and the calls go out. Two questions almost never get
asked: how many people on the list do not have the condition, and how many
people with the condition are not on it.

The obvious way to answer is to score the definition against a reference
standard and report sensitivity and PPV. That is the standard method, and this
package implements it. But it also implements the part that gets skipped: a
check on whether the data you are scoring against can support the answer at
all. When it cannot, WhoCounts refuses to print the metric.

That refusal is the point. Both of the public datasets most often used for
this work fail the check, for different reasons, and neither failure is
visible from the numbers alone.

Every result here is produced by deterministic SQL and Python. There is no
model call anywhere in the package and no API key is needed to reproduce any
figure, which is the appropriate design when the whole argument is about
numbers you can defend.
"""

__version__ = "1.1.0"
