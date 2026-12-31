"""Drafts of mails, kept as files in the helper folder until they are sent.

The id of a draft is made from its content. A draft that changes after the owner heard it gets
another id, so the yes for `jarvia mail send <id>` can only send the draft that the owner heard.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path

from jarvia.settings.mail import MailAccount, is_valid_address

DRAFTS_FOLDER_NAME = "mail-drafts"
DRAFT_ID_LENGTH = 12
_DRAFT_ID = re.compile(rf"[0-9a-f]{{{DRAFT_ID_LENGTH}}}")
_REPLY_PREFIX = re.compile(r"(re|aw|r)\s*:", re.IGNORECASE)


class DraftError(Exception):
    """The draft cannot be made, found or used."""


@dataclass(frozen=True)
class Draft:
    account_name: str
    to: str
    subject: str
    body: str
    in_reply_to: str = ""
    references: str = ""

    def draft_id(self) -> str:
        content = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:DRAFT_ID_LENGTH]

    def text(self) -> str:
        """The draft as the owner hears it."""
        return f"To: {self.to}\nSubject: {self.subject}\n\n{self.body}"

    def message(self, account: MailAccount) -> EmailMessage:
        """The mail to send from the account."""
        message = EmailMessage()
        message["From"] = account.address
        message["To"] = self.to
        message["Subject"] = self.subject
        message["Date"] = format_datetime(datetime.now(UTC))
        message["Message-ID"] = make_msgid(domain=account.address.rpartition("@")[2])
        if self.in_reply_to:
            message["In-Reply-To"] = self.in_reply_to
        if self.references:
            message["References"] = self.references
        message.set_content(self.body)
        return message


def new_draft(account_name: str, to: str, subject: str, body: str) -> Draft:
    """A draft of a new mail. Raise `DraftError` if the address or the subject is not usable."""
    if not is_valid_address(to):
        raise DraftError(f"{to} is not a mail address.")
    if "\n" in subject or "\r" in subject:
        raise DraftError("A subject has one line.")
    return Draft(account_name, to, subject.strip(), body)


def reply_draft(account_name: str, original: EmailMessage, body: str) -> Draft:
    """A draft that answers the original mail: to its sender, in the same thread."""
    # The sender, not a Reply-To, so the answer goes to the person that the owner heard of.
    sender = original.get("From")
    addresses = getattr(sender, "addresses", ())
    if not addresses or not is_valid_address(addresses[0].addr_spec):
        raise DraftError("The mail has no sender address to answer.")
    subject = _one_line(str(original.get("Subject", "")))
    if not _REPLY_PREFIX.match(subject):
        subject = f"Re: {subject}" if subject else "Re:"
    message_id = _one_line(str(original.get("Message-ID", "")))
    references = _one_line(f"{original.get('References', '')} {message_id}")
    return Draft(
        account_name,
        to=addresses[0].addr_spec,
        subject=subject,
        body=body,
        in_reply_to=message_id,
        references=references,
    )


@dataclass(frozen=True)
class DraftFolder:
    path: Path

    def store(self, draft: Draft) -> str:
        """Keep the draft and give its id."""
        draft_id = draft.draft_id()
        try:
            self.path.mkdir(parents=True, exist_ok=True)
            self._file(draft_id).write_text(
                json.dumps(asdict(draft), ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError as error:
            raise DraftError(f"The draft cannot be stored: {error.strerror}") from None
        return draft_id

    def draft(self, draft_id: str) -> Draft:
        """The draft with this id. Raise `DraftError` if there is none, or if it changed."""
        if _DRAFT_ID.fullmatch(draft_id) is None:
            raise DraftError(f"{draft_id} is not the id of a draft, such as 0123456789ab.")
        try:
            table = json.loads(self._file(draft_id).read_text(encoding="utf-8"))
            draft = Draft(**table)
        except FileNotFoundError:
            raise DraftError(f"There is no draft {draft_id}. Make a new one.") from None
        except (OSError, ValueError, TypeError):
            raise DraftError(f"The draft {draft_id} cannot be read. Make a new one.") from None
        if draft.draft_id() != draft_id:
            raise DraftError(f"The draft {draft_id} changed after it was made. Make a new one.")
        return draft

    def remove(self, draft_id: str) -> None:
        self._file(draft_id).unlink(missing_ok=True)

    def _file(self, draft_id: str) -> Path:
        return self.path / f"{draft_id}.json"


def _one_line(text: str) -> str:
    return " ".join(text.split())
