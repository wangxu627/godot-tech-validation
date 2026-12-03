# GitHub CLI --paginate --slurp 返回分页数组。仅匹配本仓库 main 的已合并 PR 的最终 SHA。
any(.[][];
    .merge_commit_sha == $sha and
    (.merged_at | type == "string" and length > 0) and
    .base.ref == "main" and
    ((.base.repo.full_name // "") | ascii_downcase) == ($repo | ascii_downcase)
)
