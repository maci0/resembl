; ---- 1002199B ----
?_4491:
    push ebp
    mov ebp, esp
    sub esp, 40
    push esi
    lea eax, [ebp+8H]
    push edi
    push eax
    lea eax, [ebp-0CH]
    push eax
    call ?_4492
    pop ecx
    lea eax, [ebp-28H]
    pop ecx
    lea esi, [ebp-0CH]
    push eax
    push 0
    push 17
    sub esp, 12
    mov edi, esp
    movsd
    movsd
    movsw
    call ?_4711
    mov esi, dword [ebp+10H]
    mov edi, dword [ebp+14H]
    mov dword [esi+8H], eax
    movsx eax, byte [ebp-26H]
    mov dword [esi], eax
    movsx eax, word [ebp-28H]
    mov dword [esi+4H], eax
    lea eax, [ebp-24H]
    push eax
    push edi
    call ?_4074
    add esp, 32
    mov dword [esi+0CH], edi
    mov eax, esi
    pop edi
    pop esi
    leave
    ret
