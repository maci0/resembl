; ---- 1001A567 ----
?_3076:
    push ebp
    mov ebp, esp
    sub esp, 204
    lea eax, [ebp-10H]
    push eax
    call near [imp_GetLocalTime]
    lea eax, [ebp-20H]
    push eax
    call near [imp_GetSystemTime]
    mov ax, word [ebp-16H]
    cmp ax, word [?_5556]
    jnz ?_3077
    mov ax, word [ebp-18H]
    cmp ax, word [?_5555]
    jnz ?_3077
    mov ax, word [ebp-1AH]
    cmp ax, word [?_5554]
    jnz ?_3077
    mov ax, word [ebp-1EH]
    cmp ax, word [?_5553]
    jnz ?_3077
    mov ax, word [ebp-20H]
    cmp ax, word [?_5552]
    jnz ?_3077
    mov eax, dword [?_5551]
    jmp ?_3081
?_3077: lea eax, [ebp-0CCH]
    push eax
    call near [imp_GetTimeZoneInformation]
    cmp eax, -1
    jz ?_3079
    cmp eax, 2
    jnz ?_3078
    cmp word [ebp-32H], 0
    jz ?_3078
    cmp dword [ebp-24H], 0
    jz ?_3078
    push 1
    pop eax
    jmp ?_3080
?_3078: xor eax, eax
    jmp ?_3080
?_3079: or eax, 0FFFFFFFFH
?_3080: push esi
    push edi
    lea esi, [ebp-20H]
    mov edi, ?_5552
    movsd
    movsd
    movsd
    movsd
    pop edi
    mov dword [?_5551], eax
    pop esi
?_3081: push eax
    movzx eax, word [ebp-4H]
    push eax
    movzx eax, word [ebp-6H]
    push eax
    movzx eax, word [ebp-8H]
    push eax
    movzx eax, word [ebp-0AH]
    push eax
    movzx eax, word [ebp-0EH]
    push eax
    movzx eax, word [ebp-10H]
    push eax
    call ?_3600
    mov ecx, dword [ebp+8H]
    add esp, 28
    test ecx, ecx
    jz ?_3082
    mov dword [ecx], eax
?_3082: leave
    ret
