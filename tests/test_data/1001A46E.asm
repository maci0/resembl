; ---- 1001A46E ----
?_3063:
    push ebp
    mov ebp, esp
    push esi
    push dword [ebp+8H]
    call ?_3366
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_3064
    push dword [ebp+8H]
    mov esi, eax
    call ?_3370
    add esp, 20
    mov eax, esi
    pop esi
    pop ebp
    ret
