import random
import re
import unicodedata


LANGUAGE_NAMES_ES = {
    "es": "Español",
    "en": "Inglés",
    "fr": "Francés",
    "de": "Alemán",
    "it": "Italiano",
    "pt": "Portugués",
    "zh-cn": "Chino simplificado",
    "zh-tw": "Chino tradicional",
}

LANGUAGE_ALIASES = {
    "espanol": "es",
    "ingles": "en",
    "frances": "fr",
    "aleman": "de",
    "italiano": "it",
    "portugues": "pt",
    "chino simplificado": "zh-cn",
    "chino tradicional": "zh-tw",
}

SPEECH_LANGUAGE_CODES = {
    "es": "es-ES",
    "en": "en-US",
    "fr": "fr-FR",
    "de": "de-DE",
    "it": "it-IT",
    "pt": "pt-PT",
}

EXERCISES_BY_LEVEL = {
    "facil": (
        "palabras",
        [
            "casa",
            "gato",
            "perro",
            "manzana",
            "leche",
            "sol",
            "agua",
            "libro",
        ],
    ),
    "medio": (
        "frases",
        [
            "Buenos días",
            "¿Cómo estás?",
            "Quiero un vaso de agua",
            "¿Dónde está la estación?",
            "Me gusta aprender idiomas",
            "¿Cuánto cuesta esto?",
            "Mi familia vive cerca",
            "Necesito ayuda, por favor",
        ],
    ),
    "dificil": (
        "oraciones",
        [
            "Aunque estaba lloviendo, decidimos caminar hasta la estación.",
            "Si termino mis tareas temprano, llamaré a mis amigos.",
            "La profesora explicó el ejercicio antes de que comenzara la clase.",
            "Me gustaría visitar ese país porque su historia es fascinante.",
            "Cuando llegues a casa, avísame para saber que estás bien.",
            "Practicar un poco cada día ayuda a mejorar la pronunciación.",
            "El restaurante estaba lleno, así que buscamos otro lugar para cenar.",
            "Si hubiera sabido que venías, habría preparado algo especial.",
        ],
    ),
}

ROUNDS_PER_GAME = 5
POINTS_PER_ANSWER = 10
STREAK_BONUS_EVERY = 3
STREAK_BONUS = 5
BONUS_ROUND_MULTIPLIER = 2
RECORDING_SECONDS = 6
MIN_AUDIO_PEAK = 100
TARGET_AUDIO_PEAK = 10000
MAX_AUDIO_GAIN = 4
SAMPLE_RATE = 16000


def normalize_answer(text):
    """Normaliza mayúsculas, acentos y puntuación para comparar respuestas."""
    text = normalize_text(text)
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def normalize_text(text):
    text = unicodedata.normalize("NFD", text.casefold())
    return "".join(
        character
        for character in text
        if unicodedata.category(character) != "Mn"
    )


def is_correct_answer(spoken, expected):
    return normalize_answer(spoken) == normalize_answer(expected)


def calculate_points(streak, is_bonus_round=False):
    points = POINTS_PER_ANSWER
    if streak % STREAK_BONUS_EVERY == 0:
        points += STREAK_BONUS
    if is_bonus_round:
        points *= BONUS_ROUND_MULTIPLIER
    return points


def choose_language(prompt, available_languages, excluded_code=None):
    names_to_codes = {
        normalize_text(name): code
        for code, name in available_languages.items()
        if code != "auto"
    }

    while True:
        selection = normalize_text(input(f"\n{prompt}: ").strip())
        code = names_to_codes.get(selection)
        if code is None:
            code = LANGUAGE_ALIASES.get(selection, selection)

        if code in available_languages and code != "auto":
            if code == excluded_code:
                print("Elige un idioma distinto para poder practicar.")
                continue
            name = LANGUAGE_NAMES_ES.get(
                code, available_languages[code].title()
            )
            return code, name

        print("No reconozco ese idioma. Prueba con su nombre en inglés o código.")


def choose_difficulty():
    options = {
        "1": ("facil", "Fácil"),
        "2": ("medio", "Medio"),
        "3": ("dificil", "Difícil"),
    }

    while True:
        print("\nElige la dificultad:")
        print("  1. 🐣 Fácil: palabras")
        print("  2. 🚀 Medio: frases")
        print("  3. 🧠 Difícil: oraciones")
        selection = input("Tu opción (1-3): ").strip()
        if selection in options:
            return options[selection]
        print("Opción no válida. Escribe 1, 2 o 3.")


def create_translator():
    try:
        from googletrans import LANGUAGES, Translator
    except ImportError as error:
        raise RuntimeError(
            "Falta googletrans. Instala las dependencias con: "
            "python -m pip install -r requirements.txt"
        ) from error
    return Translator(), LANGUAGES


def translate_exercise(translator, spanish_text, source_code, target_code):
    import httpx

    try:
        if source_code == "es":
            source_text = spanish_text
        else:
            source_text = translator.translate(
                spanish_text, src="es", dest=source_code
            ).text
        target_text = translator.translate(
            source_text, src=source_code, dest=target_code
        ).text
    except httpx.HTTPError as error:
        raise RuntimeError(
            f"No se pudo conectar con el servicio de traducción: {error}"
        ) from error

    return source_text, target_text


def record_answer(speech_language):
    try:
        import sounddevice as sd
        import speech_recognition as sr
    except ImportError as error:
        raise RuntimeError(
            "Faltan dependencias. Instálalas con: "
            "python -m pip install -r requirements.txt"
        ) from error

    try:
        recording = sd.rec(
            int(RECORDING_SECONDS * SAMPLE_RATE),
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
        )
        sd.wait()
    except sd.PortAudioError as error:
        raise RuntimeError(
            "No se pudo acceder al micrófono. Comprueba que esté conectado "
            "y que la aplicación tenga permiso para usarlo."
        ) from error

    recording = recording.astype("float32")
    peak_volume = float(abs(recording).max())
    if peak_volume < MIN_AUDIO_PEAK:
        return None

    gain = min(MAX_AUDIO_GAIN, TARGET_AUDIO_PEAK / peak_volume)
    recording = (recording * gain).clip(-32768, 32767).astype("int16")
    audio = sr.AudioData(recording.tobytes(), SAMPLE_RATE, 2)
    recognizer = sr.Recognizer()
    try:
        return recognizer.recognize_google(audio, language=speech_language)
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as error:
        raise RuntimeError(
            f"No se pudo conectar con el servicio de reconocimiento de voz: {error}"
        ) from error


def capture_answer(speech_language):
    for attempt in range(2):
        print(
            f"🎙️ ¡Habla ahora! Grabando durante "
            f"{RECORDING_SECONDS} segundos..."
        )
        try:
            spoken_answer = record_answer(speech_language)
        except RuntimeError as error:
            print(f"\n⚠️ {error}")
            return None

        if spoken_answer:
            return spoken_answer
        if attempt == 0:
            if spoken_answer is None:
                print("🔈 No detecté suficiente volumen del micrófono.")
            else:
                print("🤔 No pude entenderte.")
            input("Pulsa Enter y vuelve a decir la respuesta: ")

    return ""


def choose_advance_challenge(level):
    if level == "facil":
        next_level = "medio"
        challenge = random.choice(EXERCISES_BY_LEVEL[next_level][1])
        return "frase de nivel medio", challenge
    if level == "medio":
        next_level = "dificil"
        challenge = random.choice(EXERCISES_BY_LEVEL[next_level][1])
        return "oración de nivel difícil", challenge

    challenge = (
        "De haber sabido que las decisiones tomadas entonces "
        "repercutirían durante décadas, habríamos evaluado con mayor "
        "cautela todas las alternativas disponibles."
    )
    return "oración experta", challenge


def play_game(translator, source_code, source_name, target_code, target_name):
    level, level_label = choose_difficulty()
    exercise_type, exercises = EXERCISES_BY_LEVEL[level]
    exercises = random.sample(exercises, min(ROUNDS_PER_GAME, len(exercises)))
    bonus_round_index = random.randrange(len(exercises))
    speech_language = SPEECH_LANGUAGE_CODES.get(target_code, target_code)
    score = 0
    streak = 0
    correct_answers = 0
    completed = True

    print(f"\n🎮 {level_label}: {exercise_type} | {len(exercises)} rondas")
    print(f"Verás el ejercicio en {source_name} y responderás en {target_name}.")
    print("🎁 Hay un reto sorpresa entre las rondas: ¡vale puntos dobles!")
    print("Escribe «salir» antes de una ronda si quieres terminar.\n")

    for round_number, spanish_text in enumerate(exercises, 1):
        try:
            source_text, expected_answer = translate_exercise(
                translator, spanish_text, source_code, target_code
            )
        except RuntimeError as error:
            print(f"\n⚠️ {error}")
            return

        print(f"📣 Ronda {round_number}/{len(exercises)}")
        is_bonus_round = round_number - 1 == bonus_round_index
        if is_bonus_round:
            print("   🎁 ¡RETO SORPRESA! Esta ronda vale el doble.")
        print(f"   🗣️ Di «{source_text}» en {target_name}:")
        command = input("   Pulsa Enter para hablar o escribe «salir»: ").strip()
        if command.casefold() == "salir":
            print("\n⏹️ Terminaste la partida antes de completar todas las rondas.")
            completed = False
            break

        spoken_answer = capture_answer(speech_language)
        if spoken_answer is None:
            return

        if not spoken_answer:
            print(
                "No pude reconocer la respuesta después de dos intentos. "
                "Habla cerca del micrófono y responde en el idioma indicado. "
                "Esta ronda no suma puntos."
            )
            streak = 0
            print(f"   La respuesta era: {expected_answer}\n")
            continue

        print(f"👂 Escuché: {spoken_answer}")
        if is_correct_answer(spoken_answer, expected_answer):
            correct_answers += 1
            streak += 1
            earned_points = calculate_points(streak, is_bonus_round)
            if streak % STREAK_BONUS_EVERY == 0:
                print("🔥 ¡Racha! Bonus de 5 puntos.")
            if is_bonus_round:
                print("✨ ¡Puntos dobles por completar el reto sorpresa!")
            score += earned_points
            print(f"✅ ¡Correcto! +{earned_points} puntos.")
        else:
            streak = 0
            print(f"❌ Casi. La respuesta correcta era: {expected_answer}")

        print(f"⭐ Puntaje: {score}\n")

    advance_challenge_completed = False
    if completed and correct_answers == len(exercises):
        challenge_label, challenge_text = choose_advance_challenge(level)
        print("\n" + "=" * 48)
        print("🌟 ¡PERFECTO! DESBLOQUEASTE UN RETO EXTRA")
        print(f"Solo una pregunta: {challenge_label}.")
        print("=" * 48)

        try:
            challenge_source, challenge_answer = translate_exercise(
                translator, challenge_text, source_code, target_code
            )
        except RuntimeError as error:
            print(f"\n⚠️ No se pudo preparar el reto extra: {error}")
            return

        print(f"🗣️ Di «{challenge_source}» en {target_name}:")
        command = input("Pulsa Enter para hablar o escribe «salir» para omitir: ")
        if command.strip().casefold() != "salir":
            challenge_spoken = capture_answer(speech_language)
            if challenge_spoken is None:
                return
            if challenge_spoken and is_correct_answer(
                challenge_spoken, challenge_answer
            ):
                score += POINTS_PER_ANSWER * BONUS_ROUND_MULTIPLIER
                advance_challenge_completed = True
                print(
                    f"🎉 ¡Reto extra superado! +"
                    f"{POINTS_PER_ANSWER * BONUS_ROUND_MULTIPLIER} puntos."
                )
            else:
                print(
                    f"💡 El reto extra era: {challenge_answer}. "
                    "¡Puedes intentarlo de nuevo en otra partida!"
                )
        else:
            print("⏭️ Omitiste el reto extra.")

    print("\n🏁 ¡Fin del juego!")
    print(
        f"Resultado: {correct_answers} respuestas correctas "
        f"de {len(exercises)} rondas, {score} puntos."
    )
    if advance_challenge_completed:
        print("🏆 ¡Completaste también el reto del siguiente nivel!")
    elif completed and correct_answers == len(exercises):
        print("⭐ ¡Partida perfecta! Desbloqueaste el reto extra.")
    elif correct_answers >= len(exercises) // 2:
        print("👏 ¡Buen trabajo! Sigue practicando para mejorar tu racha.")
    else:
        print("💪 ¡Sigue practicando, cada ronda te ayudará a mejorar!")


def main():
    print("=" * 42)
    print("       🗣️  PRÁCTICA DE IDIOMAS  🌍")
    print("=" * 42)
    print("Elige el idioma de las consignas y el idioma de tus respuestas.")

    try:
        translator, available_languages = create_translator()
    except RuntimeError as error:
        print(f"\n⚠️ {error}")
        return

    source_code, source_name = choose_language(
        "¿En qué idioma vas a leer?",
        available_languages,
    )
    target_code, target_name = choose_language(
        "¿Qué idioma vas a hablar?",
        available_languages,
        excluded_code=source_code,
    )

    while True:
        play_game(
            translator,
            source_code,
            source_name,
            target_code,
            target_name,
        )
        play_again = input(
            "\n¿Quieres jugar otra vez con estos idiomas? (s/n): "
        ).strip().casefold()
        if play_again not in ("s", "si", "sí"):
            print("¡Gracias por jugar! 👋")
            break


if __name__ == "__main__":
    main()
