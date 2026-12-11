; ---- 10021EE0 ----
?_4550:
    cmp eax, -3
    jnz ?_4551
    mov dword [?_5621], 1
    jmp near [imp_GetACP]
