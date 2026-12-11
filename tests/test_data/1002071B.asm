; ---- 1002071B ----
?_4263:
    inc dword [?_5577]
    push 4096
    call ?_3109
    pop ecx
    mov ecx, dword [esp+4H]
    test eax, eax
    mov dword [ecx+8H], eax
    jz ?_4264
    or dword [ecx+0CH], 08H
    mov dword [ecx+18H], 4096
    jmp ?_4265
?_4264: or dword [ecx+0CH], 04H
    lea eax, [ecx+14H]
    mov dword [ecx+8H], eax
    mov dword [ecx+18H], 2
?_4265: mov eax, dword [ecx+8H]
    and dword [ecx+4H], 00H
    mov dword [ecx], eax
    ret
