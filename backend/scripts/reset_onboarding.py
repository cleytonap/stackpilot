"""
reset_onboarding.py — Reseta o onboarding de um número WhatsApp para testes.

Uso:
    python scripts/reset_onboarding.py +5511999990000
    python scripts/reset_onboarding.py +5511999990000 --hard

Opções:
    --hard   Deleta o User inteiro além de resetar o contact (simula pessoa nova)
    --dry    Só mostra o que faria, sem alterar nada

Exemplos:
    # Soft reset: deszvincula o user e limpa o estado de onboarding
    python scripts/reset_onboarding.py +5511999990000

    # Hard reset: apaga o User e todo seu histórico (credenciais, workspace, etc.)
    python scripts/reset_onboarding.py +5511999990000 --hard

    # Via docker no servidor:
    docker compose -f docker-compose.prod.yml exec backend \\
        python scripts/reset_onboarding.py +5511999990000
"""

import sys
import os


def main():
    args = sys.argv[1:]
    if not args:
        print("Uso: python scripts/reset_onboarding.py <phone> [--hard] [--dry]")
        print("Ex:  python scripts/reset_onboarding.py +5511999990000")
        sys.exit(1)

    phone = args[0].strip().replace(" ", "").replace("-", "")
    hard = "--hard" in args
    dry = "--dry" in args

    if dry:
        print(f"[DRY RUN] Simulando reset para {phone} (hard={hard})")

    # Inicializar app context
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from app.db.session import SessionLocal
    from app.models.contact import Contact
    from app.models.user import User

    db = SessionLocal()
    try:
        phone_variants = [
            phone,
            phone.replace("+", ""),
            "+" + phone.replace("+", "")
        ]

        contacts = db.query(Contact).filter(
            Contact.channel_type == "whatsapp",
            Contact.channel_identifier.in_(phone_variants),
        ).all()

        if not contacts:
            print(f"❌ Nenhum contato encontrado para {phone}")
            sys.exit(1)

        from sqlalchemy.orm.attributes import flag_modified

        for contact in contacts:
            print(f"📋 Contact ID {contact.id} | workspace_id={contact.workspace_id} | user_id={contact.user_id} | state={_get_state(contact)}")

            user_id = contact.user_id
            user = None
            if user_id:
                user = db.query(User).filter(User.id == user_id).first()
                if user:
                    print(f"👤 User ID {user.id} | email={user.email} | whatsapp={user.whatsapp_phone}")

            if dry:
                print()
                print("O que seria feito:")
                print(f"  • contact.user_id         → None")
                print(f"  • contact.collected_data  → {{}}")
                print(f"  • contact.name            → None")
                if user:
                    print(f"  • user.whatsapp_phone     → None")
                    print(f"  • user.whatsapp_verified  → False")
                    if hard:
                        print(f"  • User {user.id} ({user.email}) → DELETADO")
                print("Execute sem --dry para aplicar.")
                continue

            # Aplicar reset
            if user:
                user.whatsapp_phone = None
                user.whatsapp_verified = False
                user.whatsapp_verified_at = None
                if hard:
                    db.delete(user)
                    print(f"   User {user_id} ({user.email}) foi deletado.")
                else:
                    print(f"   User {user_id} desvinculado (conta mantida).")

            contact.user_id = None
            contact.collected_data = {}
            contact.name = None
            flag_modified(contact, "collected_data")

        if not dry:
            db.commit()
            print()
            print(f"✅ Reset concluído para {phone} ({len(contacts)} contatos resetados)!")
            print("   O número pode passar pelo onboarding novamente.")

    except Exception as e:
        db.rollback()
        print(f"❌ Erro: {e}")
        raise
    finally:
        db.close()


def _get_state(contact):
    data = contact.collected_data or {}
    return data.get("onboarding_state", "new")


if __name__ == "__main__":
    main()
