; ---- 10009E04 ----
?_1038:
    call ?_2765
    call ?_1158
    mov ecx, dword [?_5775]
    push ecx
    call ?_1040
    add esp, 4
    cmp eax, -1
    mov dword [?_5759], eax
    jnz ?_1039
    push 1
    push ?_5219
    push 987
    push ?_5209
    call ?_0267
    add esp, 16
    add esp, 1284
    ret
