; ---- 1000E6FA ----
?_1605:
    mov eax, dword [eax+14H]
    xor edx, edx
    mov dx, word [esi+14H]
    push edx
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jnz ?_1606
    mov eax, 1
    pop esi
    ret
