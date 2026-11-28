Talking-Head Editor cuts vertical talking-head footage inside DesireCore. It preserves the speaker’s voice and meaning, trims dead air and redundant pauses, adds captions and explanatory motion, and delivers an MP4 preview, SRT captions, a cover, and edit notes.

### 1. Install from the marketplace

In the DesireCore desktop app on macOS, open **Market** from the left sidebar and search for **Talking-Head Editor**. Open the listing with the green microphone icon and click **Install**. Open its chat after installation. You can return to it from the chat sidebar later.

![Talking-Head Editor in the DesireCore marketplace, with the Install button at the upper right](https://raw.githubusercontent.com/desirecore-agent/talking-head-editor/a8bef6fcf6007bcb5e55ea9f66614da41039ea5b/docs/images/01-market-en.png)

### 2. Attach your footage in chat

Drag the video from Finder into the chat, or click **+ (Add file or folder)** below the composer and select it in the file picker. When the filename appears above the message field, describe what to keep, cut, or change, then click **Send**.

If you recorded several takes of the same segment, attach them together and explain how to choose between them. You can attach your editing playbook as well.

![The DesireCore composer with sample.mp4 attached, plus the attachment, work directory, and send controls](https://raw.githubusercontent.com/desirecore-agent/talking-head-editor/a8bef6fcf6007bcb5e55ea9f66614da41039ea5b/docs/images/02-compose-en.png)

Here is a first message you can adapt.

> Edit the attached talking-head video. Keep the original voice and meaning, trim dead air, and show each caption as a whole. Share the edit plan first. After I approve it, save the MP4, SRT, cover, and edit notes in an output folder under the current work directory.

### 3. Choose a delivery location if needed

By default, use the agent’s `workspace`, shown below the composer. To save into your own project folder, click the folder icon to open **Work Directory**. Select an existing directory or click **+ Add Directory…**. Pick a folder in the system dialog, then select the added directory from the list. When the directory name changes in the toolbar, specify a location relative to it, such as `output/`.

![The Work Directory menu shows the current workspace and Add Directory](https://raw.githubusercontent.com/desirecore-agent/talking-head-editor/a8bef6fcf6007bcb5e55ea9f66614da41039ea5b/docs/images/03-work-directory-en.png)

### 4. Approve the edit plan and review the cut

1. If you asked for a plan first, use the same chat to refine the opening line, cuts, captions, and graphics. Reply with approval when you are ready for the agent to edit.
2. If DesireCore requests approval, review the proposed operation and the files involved. If preflight flags missing offline transcription, a local model, subtitle fonts, or tool-capable compute, follow that feedback before continuing.
3. Find the deliverables at the locations in the agent’s reply. You can also open **Work Directory**, click the folder icon beside the relevant directory to open it in Finder, and browse to `output/`. Play the MP4 to check the wording, caption timing, cuts, and ending. Request revisions in the same chat using timestamps or the matching spoken lines.
