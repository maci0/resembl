; ---- 1001016A ----
?_1853:
    mov edx, dword [esi+14H]
    push edx
    call ?_2706
    mov edi, eax
    add esp, 4
    test edi, edi
    jnz ?_1854
    pop edi
    pop esi
    mov eax, 1
    pop ebx
    ret
