; ---- 100207B8 ----
?_4270:
    push ebp
    mov ebp, esp
    mov eax, dword [ebp+8H]
    test eax, eax
    jnz ?_4271
    pop ebp
    ret
