; ---- 10021EC0 ----
?_4549:
    mov eax, dword [esp+4H]
    and dword [?_5621], 00H
    cmp eax, -2
    jnz ?_4550
    mov dword [?_5621], 1
    jmp near [imp_GetOEMCP]
