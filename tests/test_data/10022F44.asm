; ---- 10022F44 ----
?_4773:
    push ebp
    mov ebp, esp
    cmp dword [ebp+10H], 0
    jnz ?_4774
    xor eax, eax
    pop ebp
    ret
