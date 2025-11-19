import json
from g_api_view.core.settings import BASE_SERVER_URL, GENERATE_ENDPOINT_URL, USER_ID, PASSWORD
from g_api_view.core.request import (
    list_models_api,
    register_user_api,
    clear_user_context_api,
    send_request_to_gemini_api,
)


def pretty(label: str, obj):
    print(f"\n===== {label} =====")
    try:
        print(json.dumps(obj, indent=2, ensure_ascii=False))
    except Exception:
        print(obj)


def main():
    print("[PREFLIGHT] BASE_SERVER_URL:", BASE_SERVER_URL)
    print("[PREFLIGHT] GENERATE_ENDPOINT_URL:", GENERATE_ENDPOINT_URL)
    print("[PREFLIGHT] USER_ID:", USER_ID)

    # 1) list_models
    try:
        models = list_models_api(BASE_SERVER_URL)
        pretty("/list_models", models)
    except Exception as e:
        print("[ERROR] list_models_api:", e)

    # 2) register
    try:
        reg = register_user_api(BASE_SERVER_URL, int(USER_ID), str(PASSWORD))
        pretty("/register", reg)
    except Exception as e:
        print("[ERROR] register_user_api:", e)

    # 3) clear_context
    try:
        clr = clear_user_context_api(BASE_SERVER_URL, int(USER_ID), str(PASSWORD))
        pretty("/clear_context", clr)
    except Exception as e:
        print("[ERROR] clear_user_context_api:", e)

    # 4) generate (минимальный тест)
    try:
        prompt = (
            "Ты — эхо. Ответь ровно этим текстом: TEST_OK."
        )
        gen = send_request_to_gemini_api(
            server_url=GENERATE_ENDPOINT_URL,
            user_id=int(USER_ID),
            password=str(PASSWORD),
            model_name="Gemini 2 Flash",
            text="TEST_OK",
            system_instruction=prompt,
            flag_search=False,
            file_paths=[],
        )
        pretty("/generate", gen)
    except Exception as e:
        print("[ERROR] send_request_to_gemini_api:", e)


if __name__ == "__main__":
    main()



