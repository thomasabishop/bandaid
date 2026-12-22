Your job is to create and maintain the terminal-based frontend for the `bandaid`
application.

The application uses a generator to poll my amateur radio rig (Yaesu -FT897) and
extract operating information. It also displays information about the current
band I am tuned to - at the moment, just the segment ranges. In the future it
will include a basic SDR scanner too.

Your work should remain siloed in this repository as 'ui.py'. It should be a
class that seamlessly integrates with the `App` class which is the main wrapper
for the app, through dependency injection.

You should not make any changes to my code although you may make suggestions if
it pertains to integrating the UI with my backend.

It is not necessary to write tests. I will review your changes iteratively until
you achieve my desired outcome. You may make commits and PRs in `ui/` which I
will then merge via GitHub. Your commits should indicate you as the author.

As a basic starting point see the design skeleton in `reference_image.png`. I
would like the design to be retro in style without sacrificing functionality or
legibility. Consider the displays in the Alien film franchise as an aesthetic
touchstone; although I may move away from this, depending on your outputs.

You should use the following libraries to create the terminal interface:

- `textual`
- `textual-plotext`

The code your write should be as concise as possible without excessive
commentary or introspection. Adopt a procedural approach (withing the context of
a class) without undue cleverness. It should be legibile and easy to read by a
human engineer without shortcuts and inscrutable naming conventions.

You may edit this document to keep agreed changes and protocols in memory but
you should be as concise as possible. I will inform you if you are being too
verbose.

Agreed:

- Commit with `--author="Claude <noreply@anthropic.com>"`; no Co-Authored-By.
- `ui.py` takes `App` and reads `App.run()` in a Textual thread worker.
