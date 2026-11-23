from reqs import lists_db
from reqs import reviews_db
import terminal_ui


def _format_timestamps(created_at, edited_at):
    stamp = created_at.strftime("%Y-%m-%d %H:%M")
    if edited_at is not None:
        stamp += f", edited {edited_at.strftime('%Y-%m-%d %H:%M')}"
    return stamp


def _write_or_edit_review(conn, user_id, list_id, existing_content):
    if existing_content is not None:
        print(f"\nCurrent review:\n{existing_content}")
        prompt = "\nNew review (max 4000 chars, or Enter to cancel): "
    else:
        prompt = "\nWrite your review (max 4000 chars, or Enter to cancel): "

    content = input(prompt).strip()
    if not content:
        return "Cancelled."

    if len(content) > 4000:
        return "Review must be 4000 characters or fewer."

    reviews_db.update_review(conn, user_id, list_id, content)
    if existing_content is not None:
        return "Review updated."
    return "Review posted."


def _delete_review_flow(conn, user_id, list_id, is_owner, reviews, has_my_review):
    if is_owner:
        if not reviews:
            return "No reviews to delete."

        pick, msg = terminal_ui.numbered_pick(reviews, "Delete which review? (number): ")
        if pick is None:
            return msg

        target_id, target_name, _, _, _ = pick
        if input(f"Delete review by {target_name}? (y/n): ").strip().lower() != "y":
            return "Cancelled."

        if not reviews_db.delete_review(conn, list_id, target_id):
            return "Review could not be deleted."
        return f"Deleted review by {target_name}."

    if not has_my_review:
        return "You have not written a review for this list."

    if input("Delete your review? (y/n): ").strip().lower() != "y":
        return "Cancelled."

    if not reviews_db.delete_review(conn, list_id, user_id):
        return "Review could not be deleted."
    return "Your review was deleted."


def reviews_menu(conn, user, list_id):
    me = user["user_id"]
    message = ""

    while True:
        header = lists_db.get_list_header(conn, list_id, me)
        if header is None:
            return "List not found."

        list_name, is_public, owner_id, owner_name = header
        is_owner = owner_id == me
        reviews = reviews_db.get_visible_reviews(conn, list_id, me, is_public, is_owner)

        my_review = None
        for uid, _, content, _, _ in reviews:
            if uid == me:
                my_review = content
                break

        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print(f"\n=== Reviews for '{list_name}' (by {owner_name}) ===")
        if not is_public and not is_owner:
            print("(Private list — only you and the list owner can see your review)")

        if reviews:
            for i, (uid, uname, content, created_at, edited_at) in enumerate(reviews, 1):
                tag = " (you)" if uid == me else ""
                dates = _format_timestamps(created_at, edited_at)
                print(f"\n{i}. {uname}{tag} ({dates}):")
                print(f"   {content}")
        else:
            print("\nNo reviews yet.")

        has_my_review = my_review is not None
        can_delete = (is_owner and len(reviews) > 0) or has_my_review

        print("\n1. Edit my review" if has_my_review else "\n1. Leave a review")
        if can_delete:
            print("2. Delete a review" if is_owner else "2. Delete my review")
        print("0. Back")

        choice = input("Choose: ").strip()
        if choice == "0":
            return ""
        elif choice == "1":
            message = _write_or_edit_review(conn, me, list_id, my_review)
        elif choice == "2" and can_delete:
            message = _delete_review_flow(conn, me, list_id, is_owner, reviews, has_my_review)
        else:
            message = "Please pick a number from the list."