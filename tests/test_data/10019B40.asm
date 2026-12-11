; ---- 10019B40 ----
?_2960:
    push ecx
    mov eax, dword [esp+8H]
    lea edx, [esp+8H]
    mov ecx, dword [eax+0AH]
    lea eax, [esp]
    push ecx
    push edx
    push 0
    push eax
    call ?_2425
    mov eax, dword [esp+18H]
    add esp, 16
    test eax, eax
    jz ?_2961
    mov ax, word [eax]
    pop ecx
    ret
