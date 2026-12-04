import type { Comment } from '../types/ticket'
import { formatDate } from './formatDate'

export interface CommentListProps {
  comments: Comment[]
}

export function CommentList({ comments }: CommentListProps) {
  return (
    <ul className="plain-list">
      {comments.map((comment) => (
        <li key={comment.id} className="comment">
          <p className="description">{comment.body}</p>
          <p className="meta">{comment.author_name} · {formatDate(comment.created_at)}</p>
        </li>
      ))}
    </ul>
  )
}
