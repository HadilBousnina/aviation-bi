import json

import streamlit as st

import assistant
import config  # charge le fichier .env

st.set_page_config(page_title="Assistant", page_icon="💬", layout="wide")

st.title("Assistant")
st.write("Pose une question sur les retards, les compagnies, les routes ou les trajets.")
st.caption(
    f"Mode : {assistant.description_mode()}. "
    "En mode règles, utilise des codes d'aéroports (LAX, JFK...)."
)

st.markdown(
    "**Exemples :** « Quels sont les 5 aéroports les plus en retard ? », "
    "« Quelle compagnie est la plus ponctuelle ? », "
    "« Statistiques de retard de LAX vers JFK », "
    "« Trouve-moi un trajet de Chicago à Seattle », "
    "« Quels sont les aéroports les plus connectés ? »"
)


@st.cache_data
def executer_cache(outil, params_json):
    return assistant.executer(outil, json.loads(params_json))


if "messages" not in st.session_state:
    st.session_state["messages"] = []

for message in st.session_state["messages"]:
    with st.chat_message(message["role"]):
        st.write(message["texte"])
        if message.get("tableau") is not None:
            st.dataframe(message["tableau"], hide_index=True)

question = st.chat_input("Pose ta question...")

if question:
    st.session_state["messages"].append({"role": "user", "texte": question})
    with st.chat_message("user"):
        st.write(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Je réfléchis..."):
                demande, mode = assistant.comprendre(question)
                resultat = executer_cache(
                    str(demande.get("outil")),
                    json.dumps(demande.get("parametres") or {}, sort_keys=True),
                )
            if resultat.get("texte"):
                texte = f"**{resultat['titre']}**\n\n{resultat['texte']}"
            else:
                texte = f"**{resultat['titre']}**"
            tableau = resultat.get("tableau")

            st.write(texte)
            if tableau is not None:
                st.dataframe(tableau, hide_index=True)
            st.caption(f"Outil utilisé : {demande.get('outil')} (compréhension par {mode})")

            st.session_state["messages"].append(
                {"role": "assistant", "texte": texte, "tableau": tableau}
            )
        except Exception as erreur:
            st.error(f"Erreur : {erreur}")