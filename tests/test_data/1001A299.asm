; ---- 1001A299 ----
?_3039:
    push ebp
    mov ebp, esp
    sub esp, 32
    mov eax, dword [ebp+8H]
    push esi
    mov dword [ebp-18H], eax
    mov dword [ebp-20H], eax
    lea eax, [ebp+10H]
    mov dword [ebp-14H], 66
    push eax
    lea eax, [ebp-20H]
    push dword [ebp+0CH]
    mov dword [ebp-1CH], 2147483647
    push eax
    call ?_3442
    add esp, 12
    dec dword [ebp-1CH]
    mov esi, eax
    js ?_3040
    mov eax, dword [ebp-20H]
    and byte [eax], 00H
    jmp ?_3041
?_3040: lea eax, [ebp-20H]
    push eax
    push 0
    call ?_3427
    pop ecx
    pop ecx
?_3041: mov eax, esi
    pop esi
    leave
    ret
