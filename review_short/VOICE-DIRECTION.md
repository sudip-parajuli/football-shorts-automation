# FootyBitez narration direction

| Format | Delivery | Where to leave room |
| --- | --- | --- |
| News and transfers | Urgent and conversational. Lead with the verified development. Stress the key name, club, or fee. Distinguish a report from a confirmed deal. | Trim inter-sentence gaps while keeping names and numbers intelligible. |
| Rules, tactics and stats | Confident and brisk. Lift the hook question and land the answer firmly. | Give the rule, number, or tactical term a beat. |
| Stories and comebacks | Open quickly. Change pace and level as the stakes change. | Give tension room, then let the climax carry the energy. |

In the review manifest, split narration into spoken beats. Set each beat’s pace, gain and pause. Write the hook to make sense in its first two seconds. Check what the viewer sees at each line, especially when wording points to a catch, hand signal, or pitch location. Keep source details with the episode.

## From review render to upload

- Edit the episode manifest to pair each visual with its spoken line and choose a cue when it adds information. The renderer supports `whistle_hit`, `clock`, `buzzer`, and `sub_drop`. A blank cue leaves the beat clean.
- Open the **Directed Short review** run and download its artifact. Review the MP4 and the included publication metadata. The run summary gives the MP4's SHA-256.
- On **Daily YouTube Upload**, select the branch containing this workflow and supply the review run ID and SHA-256. Leave `publish` off to validate the hosted artifact. Turn it on only for the exact version approved for public release. This route uploads only to FootyBitez and uses the existing `YOUTUBE_TOKEN_JSON` secret.
- The review job itself has no YouTube credentials and produces an artifact. The manual upload job checks the artifact, its review run, and the destination channel before sending it to YouTube.
