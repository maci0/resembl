; ---- 1001AA6A ----
?_3143:
    push ebp
    mov ebp, esp
    push esi
    push dword [ebp+14H]
    call ?_3366
    push dword [ebp+14H]
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_3144
    push dword [ebp+14H]
    mov esi, eax
    call ?_3370
    add esp, 24
    mov eax, esi
    pop esi
    pop ebp
    ret
