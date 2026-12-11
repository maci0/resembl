; ---- 1000B935 ----
?_1235:
    mov edx, dword [esi+4H]
    push edx
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1236
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
