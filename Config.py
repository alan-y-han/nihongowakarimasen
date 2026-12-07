import pycountry

from Types import ServiceTier

# Language pair for offline Whisper / translation labels
fromLang = "Japanese"
fromLangCode = pycountry.languages.get(name=fromLang).alpha_2
toLang = "English"
toLangCode = pycountry.languages.get(name=toLang).alpha_2

# Offline path placeholders. Prefer --input / --output, or leave these and get prompted.
folder = "C:/Users/pathToFolder/"
file = "videoFile"
fileExtension = ".mp4"

inputFile = folder + file + fileExtension
outputFile = folder + file

# Show-specific prompt text lives in prompts/*.json (PROMPT_FILE / --prompt-file).
# Model / cost knobs stay here:
chatGPTServiceTier: ServiceTier = "flex"  # set to "flex" to save cost
chatGPTModel: str = "gpt-5.1"
# Realtime path model (improve / translate)
realtimeChatGPTModel: str = "gpt-5.4-mini"
chatGPTReasoningEffort = "low"
